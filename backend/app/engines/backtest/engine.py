from __future__ import annotations
import uuid
import logging
from decimal import Decimal
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.schemas.market import MarketType
from app.schemas.market_data import CanonicalBar, Timeframe
from app.schemas.backtest import (
    BacktestConfig,
    BacktestRunResponse,
    MultiAssetBacktestRunResponse,
    OutOfSampleResponse,
    SensitivityScenario,
    SensitivityAnalysisResponse,
    Order,
    OrderStatus,
    OrderSide,
    OrderType,
    ExecutionMode,
    PositionSnapshot,
    BenchmarkMetrics,
    PerformanceMetrics,
)
from app.models.backtest import BacktestRecord, BacktestTradeRecord
from app.engines.market_data.engine import market_data_engine
from app.engines.market_data.validators import deduplicate_bars, validate_chronological_bars
from app.engines.backtest.portfolio import SimulatedPortfolio
from app.engines.backtest.execution import ExecutionModel
from app.engines.backtest.strategy import (
    BaseStrategy,
    StrategyContext,
    MultiAssetStrategyContext,
    StrategyRegistry,
)
from app.engines.backtest.metrics import (
    calculate_performance_metrics,
    calculate_benchmark_metrics,
)

logger = logging.getLogger(__name__)


class BacktestEngine:
    """
    Research-Grade Historical Replay & Portfolio Simulation Engine.
    Supports:
    - Single-asset & multi-asset synchronized chronological replay
    - Zero look-ahead bias enforcement
    - Realistic friction modeling (configurable fee & slippage bps)
    - Benchmark-relative quantitative analytics (Beta, Alpha, Tracking Error, Info Ratio)
    - Out-of-sample / walk-forward evaluation
    - Cost & slippage sensitivity matrices
    - Database persistence and reproducibility
    """
    def __init__(self, config: Optional[BacktestConfig] = None):
        self.config = config or BacktestConfig()

    def run_replay(
        self,
        bars: List[CanonicalBar],
        strategy: BaseStrategy,
        config: Optional[BacktestConfig] = None,
        benchmark_bars: Optional[List[CanonicalBar]] = None,
        benchmark_symbol: Optional[str] = None,
    ) -> BacktestRunResponse:
        """
        Executes a deterministic historical replay over a verified sequence of OHLCV bars.
        """
        cfg = config or self.config
        if not bars:
            raise ValueError("Cannot run backtest with empty historical bars sequence.")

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
            # 1. Fill Pending Orders from Previous Bar at Bar Open (Strict No Look-Ahead)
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
                    pending_orders.append(new_order)
                elif cfg.execution_mode == ExecutionMode.CURRENT_BAR_CLOSE:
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
        annualization = 365.0 if market_type == MarketType.CRYPTO else 252.0
        metrics = calculate_performance_metrics(
            equity_curve=portfolio.equity_curve,
            trades=portfolio.trades,
            initial_capital=cfg.initial_capital,
            total_fees_paid=portfolio.total_fees_paid,
            annualization_factor=annualization,
        )

        # Benchmark comparison metrics
        b_metrics: Optional[BenchmarkMetrics] = None
        target_bench_bars = benchmark_bars or clean_bars
        target_bench_sym = benchmark_symbol or symbol
        b_metrics = calculate_benchmark_metrics(
            strategy_equity_curve=portfolio.equity_curve,
            benchmark_bars=target_bench_bars,
            benchmark_symbol=target_bench_sym,
            annualization_factor=annualization,
        )
        metrics.benchmark_metrics = b_metrics

        final_positions: List[PositionSnapshot] = [
            pos.to_snapshot() for pos in portfolio.positions.values() if pos.quantity > Decimal("0")
        ]

        return BacktestRunResponse(
            symbol=symbol,
            market_type=market_type,
            timeframe=timeframe_str,
            strategy_name=strategy.name,
            strategy_params=strategy.params,
            bars_processed=len(clean_bars),
            config=cfg,
            metrics=metrics,
            benchmark_metrics=b_metrics,
            final_positions=final_positions,
            equity_curve=portfolio.equity_curve,
            trades=portfolio.trades,
        )

    def run_multi_asset_replay(
        self,
        bars_by_symbol: Dict[str, List[CanonicalBar]],
        strategy: BaseStrategy,
        config: Optional[BacktestConfig] = None,
        benchmark_symbol: Optional[str] = "BTC/USDT",
    ) -> MultiAssetBacktestRunResponse:
        """
        Executes a synchronized multi-asset historical replay.
        Timesteps are synchronized across all assets chronologically with zero look-ahead bias.
        """
        cfg = config or self.config
        if not bars_by_symbol:
            raise ValueError("Cannot run multi-asset backtest with empty bars dictionary.")

        # Clean and validate bars per symbol
        clean_bars_by_symbol: Dict[str, List[CanonicalBar]] = {}
        bars_count_by_symbol: Dict[str, int] = {}
        all_timestamps = set()
        market_type = MarketType.CRYPTO
        timeframe_str = "1d"

        for sym, bars in bars_by_symbol.items():
            if not bars:
                continue
            clean = deduplicate_bars(bars)
            valid, errors = validate_chronological_bars(clean)
            if not valid:
                raise ValueError(f"Bars for {sym} failed chronological validation: {errors}")
            clean_bars_by_symbol[sym] = clean
            bars_count_by_symbol[sym] = len(clean)
            market_type = clean[0].market_type
            timeframe_str = clean[0].timeframe.value
            for b in clean:
                all_timestamps.add(b.timestamp)

        if not all_timestamps:
            raise ValueError("No valid timestamps found across supplied instruments.")

        sorted_timestamps = sorted(all_timestamps)

        # Index bars by (symbol, timestamp) for rapid synchronized retrieval
        bar_lookup: Dict[str, Dict[datetime, CanonicalBar]] = {}
        for sym, bars in clean_bars_by_symbol.items():
            bar_lookup[sym] = {b.timestamp: b for b in bars}

        portfolio = SimulatedPortfolio(initial_capital=cfg.initial_capital)
        execution_model = ExecutionModel(config=cfg)

        pending_orders: List[Order] = []
        history_by_symbol: Dict[str, List[CanonicalBar]] = {sym: [] for sym in clean_bars_by_symbol}

        for current_time in sorted_timestamps:
            # Active bars for this exact timestamp
            current_bars: Dict[str, CanonicalBar] = {}
            for sym, t_map in bar_lookup.items():
                if current_time in t_map:
                    current_bars[sym] = t_map[current_time]

            if not current_bars:
                continue

            # 1. Fill Pending Orders from Previous Timestamp at Bar Open (Strict No Look-Ahead)
            if pending_orders and cfg.execution_mode == ExecutionMode.NEXT_BAR_OPEN:
                remaining_orders: List[Order] = []
                for order in pending_orders:
                    if order.symbol in current_bars:
                        bar = current_bars[order.symbol]
                        execution_model.try_fill_order(
                            order=order,
                            bar=bar,
                            portfolio=portfolio,
                            fill_at_open=True,
                        )
                    if order.status == OrderStatus.PENDING:
                        remaining_orders.append(order)
                pending_orders = remaining_orders

            # Append to history visible to strategy (strictly bounded to t <= current_time)
            for sym, bar in current_bars.items():
                history_by_symbol[sym].append(bar)

            # 2. Mark Portfolio to Market at Close
            current_close_prices = {sym: b.close for sym, b in current_bars.items()}
            portfolio.mark_to_market(
                timestamp=current_time,
                prices=current_close_prices,
            )

            # 3. Strategy Evaluation on Synchronized Bars
            ctx = MultiAssetStrategyContext(
                timestamp=current_time,
                current_bars=current_bars,
                history_by_symbol={sym: list(h) for sym, h in history_by_symbol.items()},
                portfolio=portfolio,
            )
            order_requests = strategy.on_bars(current_bars, ctx)

            # 4. Enqueue or Execute Orders
            for req in order_requests:
                new_order = Order(
                    order_id=f"ORD-{uuid.uuid4().hex[:8].upper()}",
                    symbol=req.symbol,
                    side=req.side,
                    order_type=req.order_type,
                    quantity=req.quantity,
                    limit_price=req.limit_price,
                    status=OrderStatus.PENDING,
                    created_at=current_time,
                )

                if cfg.execution_mode == ExecutionMode.NEXT_BAR_OPEN:
                    pending_orders.append(new_order)
                elif cfg.execution_mode == ExecutionMode.CURRENT_BAR_CLOSE:
                    if req.symbol in current_bars:
                        execution_model.try_fill_order(
                            order=new_order,
                            bar=current_bars[req.symbol],
                            portfolio=portfolio,
                            fill_at_open=False,
                        )

        # Cancel remaining pending orders
        for order in pending_orders:
            order.status = OrderStatus.CANCELLED
            order.rejection_reason = "Multi-asset simulation completed"

        annualization = 365.0 if market_type == MarketType.CRYPTO else 252.0
        metrics = calculate_performance_metrics(
            equity_curve=portfolio.equity_curve,
            trades=portfolio.trades,
            initial_capital=cfg.initial_capital,
            total_fees_paid=portfolio.total_fees_paid,
            annualization_factor=annualization,
        )

        # Benchmark comparison
        b_metrics: Optional[BenchmarkMetrics] = None
        bench_sym = benchmark_symbol or (list(clean_bars_by_symbol.keys())[0] if clean_bars_by_symbol else "BTC/USDT")
        if bench_sym in clean_bars_by_symbol:
            b_metrics = calculate_benchmark_metrics(
                strategy_equity_curve=portfolio.equity_curve,
                benchmark_bars=clean_bars_by_symbol[bench_sym],
                benchmark_symbol=bench_sym,
                annualization_factor=annualization,
            )
            metrics.benchmark_metrics = b_metrics

        final_positions: List[PositionSnapshot] = [
            pos.to_snapshot() for pos in portfolio.positions.values() if pos.quantity > Decimal("0")
        ]

        return MultiAssetBacktestRunResponse(
            symbols=list(clean_bars_by_symbol.keys()),
            market_type=market_type,
            timeframe=timeframe_str,
            strategy_name=strategy.name,
            strategy_params=strategy.params,
            bars_processed_by_symbol=bars_count_by_symbol,
            total_timesteps=len(sorted_timestamps),
            config=cfg,
            metrics=metrics,
            benchmark_metrics=b_metrics,
            final_positions=final_positions,
            equity_curve=portfolio.equity_curve,
            trades=portfolio.trades,
        )

    def run_out_of_sample_test(
        self,
        bars: List[CanonicalBar],
        strategy: BaseStrategy,
        config: Optional[BacktestConfig] = None,
        in_sample_ratio: float = 0.70,
        benchmark_symbol: Optional[str] = None,
    ) -> OutOfSampleResponse:
        """
        Executes an Out-Of-Sample / Walk-Forward evaluation.
        Strictly partitions historical bars into In-Sample (IS) and Out-Of-Sample (OOS) windows:
        - In-sample: Initial evaluation and optimization period.
        - Out-of-sample: Forward unseen test period to test for curve-fitting / overfitting.
        """
        cfg = config or self.config
        clean = deduplicate_bars(bars)
        if len(clean) < 20:
            raise ValueError(f"Insufficient bars for out-of-sample split: requires >= 20, got {len(clean)}")

        split_idx = int(len(clean) * in_sample_ratio)
        if split_idx < 10 or (len(clean) - split_idx) < 5:
            raise ValueError(f"Invalid split ratio {in_sample_ratio}: requires >= 10 IS bars and >= 5 OOS bars")

        is_bars = clean[:split_idx]
        oos_bars = clean[split_idx:]

        # Run In-Sample
        is_response = self.run_replay(
            bars=is_bars,
            strategy=strategy,
            config=cfg,
            benchmark_symbol=benchmark_symbol,
        )

        # Run Out-Of-Sample
        oos_response = self.run_replay(
            bars=oos_bars,
            strategy=strategy,
            config=cfg,
            benchmark_symbol=benchmark_symbol,
        )

        # Degradation analysis
        is_ret = is_response.metrics.total_return_pct
        oos_ret = oos_response.metrics.total_return_pct
        return_deg: Optional[Decimal] = None
        if is_ret != Decimal("0"):
            return_deg = round(oos_ret / is_ret, 4)

        sharpe_deg: Optional[Decimal] = None
        if (
            is_response.metrics.sharpe_ratio is not None
            and oos_response.metrics.sharpe_ratio is not None
            and is_response.metrics.sharpe_ratio != Decimal("0")
        ):
            sharpe_deg = round(oos_response.metrics.sharpe_ratio / is_response.metrics.sharpe_ratio, 4)

        return OutOfSampleResponse(
            in_sample_range={
                "start": is_bars[0].timestamp.isoformat(),
                "end": is_bars[-1].timestamp.isoformat(),
            },
            out_of_sample_range={
                "start": oos_bars[0].timestamp.isoformat(),
                "end": oos_bars[-1].timestamp.isoformat(),
            },
            in_sample_bars=len(is_bars),
            out_of_sample_bars=len(oos_bars),
            in_sample_metrics=is_response.metrics,
            out_of_sample_metrics=oos_response.metrics,
            return_degradation_ratio=return_deg,
            sharpe_degradation_ratio=sharpe_deg,
            in_sample_response=is_response,
            out_of_sample_response=oos_response,
        )

    def run_sensitivity_analysis(
        self,
        bars: List[CanonicalBar],
        strategy: BaseStrategy,
        base_config: Optional[BacktestConfig] = None,
        fee_bps_grid: Optional[List[Decimal]] = None,
        slippage_bps_grid: Optional[List[Decimal]] = None,
    ) -> SensitivityAnalysisResponse:
        """
        Evaluates strategy robustness across a configurable friction grid (fees & slippage).
        Identifies whether edge survives real-world market friction.
        """
        cfg = base_config or self.config
        fee_grid = fee_bps_grid or [Decimal("0.0"), Decimal("5.0"), Decimal("10.0"), Decimal("20.0")]
        slip_grid = slippage_bps_grid or [Decimal("0.0"), Decimal("5.0"), Decimal("10.0")]

        scenarios: List[SensitivityScenario] = []
        break_even_fee: Optional[Decimal] = None
        break_even_found = False

        for f_bps in sorted(fee_grid):
            for s_bps in sorted(slip_grid):
                scenario_cfg = BacktestConfig(
                    initial_capital=cfg.initial_capital,
                    fee_bps=f_bps,
                    slippage_bps=s_bps,
                    execution_mode=cfg.execution_mode,
                    allow_fractional_shares=cfg.allow_fractional_shares,
                )
                res = self.run_replay(bars=bars, strategy=strategy, config=scenario_cfg)

                if res.metrics.total_return_pct <= Decimal("0") and not break_even_found:
                    break_even_found = True
                    break_even_fee = f_bps

                scenarios.append(
                    SensitivityScenario(
                        fee_bps=f_bps,
                        slippage_bps=s_bps,
                        ending_capital=res.metrics.ending_capital,
                        net_profit=res.metrics.net_profit,
                        total_return_pct=res.metrics.total_return_pct,
                        max_drawdown_pct=res.metrics.max_drawdown_pct,
                        sharpe_ratio=res.metrics.sharpe_ratio,
                        total_fees_paid=res.metrics.total_fees_paid,
                        total_trades=res.metrics.total_trades,
                    )
                )

        baseline_return = scenarios[0].total_return_pct if scenarios else Decimal("0")
        worst_case_return = scenarios[-1].total_return_pct if scenarios else Decimal("0")

        return SensitivityAnalysisResponse(
            symbol=bars[0].symbol if bars else "UNKNOWN",
            strategy_name=strategy.name,
            bars_processed=len(bars),
            scenarios=scenarios,
            baseline_return_pct=baseline_return,
            worst_case_return_pct=worst_case_return,
            friction_break_even_found=break_even_found,
            break_even_fee_bps=break_even_fee,
        )

    async def persist_run(
        self,
        db: AsyncSession,
        response: Union[BacktestRunResponse, MultiAssetBacktestRunResponse],
        symbols: List[str],
        start_date: datetime,
        end_date: datetime,
        data_provenance: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Persists a complete backtest run and its trade ledger into PostgreSQL / SQLite.
        """
        run_uuid = uuid.uuid4()
        b_metrics_dict = response.benchmark_metrics.model_dump(mode="json") if response.benchmark_metrics else None

        record = BacktestRecord(
            id=run_uuid,
            strategy_name=response.strategy_name,
            strategy_params=response.strategy_params,
            symbols=symbols,
            market_type=response.market_type.value,
            timeframe=response.timeframe,
            start_date=start_date,
            end_date=end_date,
            initial_capital=response.config.initial_capital,
            ending_capital=response.metrics.ending_capital,
            total_return_pct=response.metrics.total_return_pct,
            fee_bps=response.config.fee_bps,
            slippage_bps=response.config.slippage_bps,
            execution_mode=response.config.execution_mode.value,
            data_provenance=data_provenance or {},
            metrics=response.metrics.model_dump(mode="json", exclude={"benchmark_metrics"}),
            benchmark_metrics=b_metrics_dict,
            status="COMPLETED",
        )
        db.add(record)

        # Add trades
        for t in response.trades:
            trade_rec = BacktestTradeRecord(
                id=uuid.uuid4(),
                backtest_id=run_uuid,
                trade_id=t.trade_id,
                order_id=t.order_id,
                symbol=t.symbol,
                side=t.side.value,
                quantity=t.quantity,
                price=t.price,
                fee=t.fee,
                slippage=t.slippage,
                timestamp=t.timestamp,
                realized_pnl=t.realized_pnl,
            )
            db.add(trade_rec)

        await db.commit()
        response.run_id = str(run_uuid)
        return str(run_uuid)

    async def get_persisted_run(
        self,
        db: AsyncSession,
        run_id: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieves a persisted backtest run and its trades by UUID.
        """
        try:
            target_uuid = uuid.UUID(run_id)
        except ValueError:
            return None

        stmt = select(BacktestRecord).where(BacktestRecord.id == target_uuid)
        res = await db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return None

        trade_stmt = select(BacktestTradeRecord).where(BacktestTradeRecord.backtest_id == target_uuid)
        trade_res = await db.execute(trade_stmt)
        trades = trade_res.scalars().all()

        return {
            "run_id": str(record.id),
            "strategy_name": record.strategy_name,
            "strategy_params": record.strategy_params,
            "symbols": record.symbols,
            "market_type": record.market_type,
            "timeframe": record.timeframe,
            "start_date": record.start_date.isoformat(),
            "end_date": record.end_date.isoformat(),
            "initial_capital": float(record.initial_capital),
            "ending_capital": float(record.ending_capital),
            "total_return_pct": float(record.total_return_pct),
            "fee_bps": float(record.fee_bps),
            "slippage_bps": float(record.slippage_bps),
            "execution_mode": record.execution_mode,
            "metrics": record.metrics,
            "benchmark_metrics": record.benchmark_metrics,
            "total_trades": len(trades),
            "trades": [
                {
                    "trade_id": t.trade_id,
                    "order_id": t.order_id,
                    "symbol": t.symbol,
                    "side": t.side,
                    "quantity": float(t.quantity),
                    "price": float(t.price),
                    "fee": float(t.fee),
                    "slippage": float(t.slippage),
                    "timestamp": t.timestamp.isoformat(),
                    "realized_pnl": float(t.realized_pnl) if t.realized_pnl is not None else None,
                }
                for t in trades
            ],
        }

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
        benchmark_symbol: Optional[str] = None,
    ) -> BacktestRunResponse:
        """
        Loads genuine historical OHLCV bars from OBSEDIAN Market Data Engine
        (persisting/retrieving via PostgreSQL/Binance) and runs backtest replay.
        """
        active_strategy = strategy or StrategyRegistry.get("sma_crossover")

        bars = await market_data_engine.get_historical_bars(
            symbol=symbol,
            market_type=market_type,
            timeframe=timeframe,
            start=start,
            end=end,
            limit=limit,
            db=db,
        )

        bench_bars = None
        if benchmark_symbol and benchmark_symbol != symbol:
            bench_bars = await market_data_engine.get_historical_bars(
                symbol=benchmark_symbol,
                market_type=market_type,
                timeframe=timeframe,
                start=start,
                end=end,
                limit=limit,
                db=db,
            )

        response = self.run_replay(
            bars=bars,
            strategy=active_strategy,
            config=config,
            benchmark_bars=bench_bars,
            benchmark_symbol=benchmark_symbol or symbol,
        )

        if db is not None and bars:
            await self.persist_run(
                db=db,
                response=response,
                symbols=[symbol],
                start_date=bars[0].timestamp,
                end_date=bars[-1].timestamp,
                data_provenance={"provider": bars[0].provenance.provider, "source": bars[0].provenance.source},
            )

        return response


# Global backtest engine instance
backtest_engine = BacktestEngine()
