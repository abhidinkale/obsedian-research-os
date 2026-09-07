from __future__ import annotations
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.schemas.market import MarketType
from app.schemas.market_data import CanonicalBar, Timeframe
from app.schemas.backtest import (
    BacktestConfig,
    BacktestRunResponse,
    Order,
    OrderStatus,
    ExecutionMode,
    PositionSnapshot,
)
from app.engines.market_data.engine import market_data_engine
from app.engines.market_data.validators import deduplicate_bars, validate_chronological_bars
from app.engines.backtest.portfolio import SimulatedPortfolio
from app.engines.backtest.execution import ExecutionModel
from app.engines.backtest.strategy import BaseStrategy, StrategyContext
from app.engines.backtest.metrics import calculate_performance_metrics


class BacktestEngine:
    """
    Core Deterministic Historical Replay Engine.
    Executes backtests strictly chronologically with zero look-ahead bias,
    complete portfolio accounting, realistic fee/slippage simulation,
    and institutional-grade performance analytics.
    """
    def __init__(self, config: Optional[BacktestConfig] = None):
        self.config = config or BacktestConfig()

    def run_replay(
        self,
        bars: List[CanonicalBar],
        strategy: BaseStrategy,
        config: Optional[BacktestConfig] = None,
    ) -> BacktestRunResponse:
        """
        Executes a deterministic historical replay over a verified sequence of OHLCV bars.
        """
        cfg = config or self.config
        if not bars:
            raise ValueError("Cannot run backtest with empty historical bars sequence.")

        # Ensure bars are deduplicated and in ascending chronological order
        clean_bars = deduplicate_bars(bars)
        valid, errors = validate_chronological_bars(clean_bars)
        if not valid:
            raise ValueError(f"Historical bars sequence failed chronological validation: {errors}")

        portfolio = SimulatedPortfolio(initial_capital=cfg.initial_capital)
        execution_model = ExecutionModel(config=cfg)

        pending_orders: List[Order] = []
        history_so_far: List[CanonicalBar] = []

        symbol = clean_bars[0].symbol
        market_type = clean_bars[0].market_type
        timeframe_str = clean_bars[0].timeframe.value

        for current_bar in clean_bars:
            # 1. Fill Pending Orders from Previous Bar (Strict No Look-Ahead)
            # Market orders placed on Bar t-1 close are filled on Bar t Open
            if pending_orders and cfg.execution_mode == ExecutionMode.NEXT_BAR_OPEN:
                remaining_orders: List[Order] = []
                for order in pending_orders:
                    trade = execution_model.try_fill_order(
                        order=order,
                        bar=current_bar,
                        portfolio=portfolio,
                        fill_at_open=True,
                    )
                    if order.status == OrderStatus.PENDING:
                        remaining_orders.append(order)
                pending_orders = remaining_orders

            # Add current bar to strictly bounded historical window visible to strategy
            history_so_far.append(current_bar)

            # 2. Update Mark-to-Market Equity at Current Bar Close
            current_prices = {current_bar.symbol: current_bar.close}
            portfolio.mark_to_market(
                timestamp=current_bar.timestamp,
                prices=current_prices,
            )

            # 3. Strategy Signal Evaluation (Strategy strictly sees history up to current_bar)
            ctx = StrategyContext(
                current_bar=current_bar,
                history=list(history_so_far),
                portfolio=portfolio,
            )
            order_requests = strategy.on_bar(current_bar, ctx)

            # 4. Enqueue or Execute Generated Orders
            for req in order_requests:
                new_order = Order(
                    order_id=f"ORD-{uuid.uuid4().hex[:8].upper()}",
                    symbol=req.symbol,
                    side=req.side,
                    order_type=req.order_type,
                    quantity=req.quantity,
                    limit_price=req.limit_price,
                    status=OrderStatus.PENDING,
                    created_at=current_bar.timestamp,
                )

                if cfg.execution_mode == ExecutionMode.NEXT_BAR_OPEN:
                    # Enqueue order for execution at the next bar's open price
                    pending_orders.append(new_order)
                elif cfg.execution_mode == ExecutionMode.CURRENT_BAR_CLOSE:
                    # Immediate fill on current bar close with slippage
                    execution_model.try_fill_order(
                        order=new_order,
                        bar=current_bar,
                        portfolio=portfolio,
                        fill_at_open=False,
                    )

        # Cancel any unfilled pending orders at the end of the simulation
        for order in pending_orders:
            order.status = OrderStatus.CANCELLED
            order.rejection_reason = "Backtest historical simulation completed"

        # Final Mark-to-Market
        if clean_bars:
            last_bar = clean_bars[-1]
            portfolio.mark_to_market(
                timestamp=last_bar.timestamp,
                prices={last_bar.symbol: last_bar.close},
            )

        # 5. Compute Quantitative Metrics
        metrics = calculate_performance_metrics(
            equity_curve=portfolio.equity_curve,
            trades=portfolio.trades,
            initial_capital=cfg.initial_capital,
            total_fees_paid=portfolio.total_fees_paid,
            annualization_factor=365.0 if market_type == MarketType.CRYPTO else 252.0,
        )

        final_positions: List[PositionSnapshot] = [
            pos.to_snapshot() for pos in portfolio.positions.values() if pos.quantity > Decimal("0")
        ]

        return BacktestRunResponse(
            symbol=symbol,
            market_type=market_type,
            timeframe=timeframe_str,
            strategy_name=strategy.name,
            bars_processed=len(clean_bars),
            config=cfg,
            metrics=metrics,
            final_positions=final_positions,
            equity_curve=portfolio.equity_curve,
            trades=portfolio.trades,
        )

    async def run_from_market_data(
        self,
        symbol: str,
        market_type: MarketType = MarketType.CRYPTO,
        timeframe: Timeframe = Timeframe.D1,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        limit: int = 100,
        strategy: Optional[BaseStrategy] = None,
        config: Optional[BacktestConfig] = None,
        db: Optional[AsyncSession] = None,
    ) -> BacktestRunResponse:
        """
        Loads genuine historical OHLCV bars from OBSEDIAN Market Data Engine
        (persisting/retrieving via PostgreSQL/Binance) and runs backtest replay.
        """
        from app.engines.backtest.strategy import SMACrossoverStrategy
        active_strategy = strategy or SMACrossoverStrategy()

        bars = await market_data_engine.get_historical_bars(
            symbol=symbol,
            market_type=market_type,
            timeframe=timeframe,
            start=start,
            end=end,
            limit=limit,
            db=db,
        )

        return self.run_replay(bars=bars, strategy=active_strategy, config=config)


# Global backtest engine instance
backtest_engine = BacktestEngine()
