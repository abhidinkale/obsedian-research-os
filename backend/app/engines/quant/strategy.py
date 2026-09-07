from __future__ import annotations
from decimal import Decimal
from typing import List, Dict, Any, Optional
from app.schemas.market_data import CanonicalBar
from app.schemas.backtest import OrderRequest, OrderSide, OrderType
from app.engines.backtest.strategy import BaseStrategy, StrategyContext, StrategyRegistry
from app.engines.quant.engine import quant_engine


class QuantSignalStrategy(BaseStrategy):
    """
    Backtesting strategy driven by the Quant Signal Engine.
    Executes systematic entries and exits based on multi-factor composite scores:
    - Enters LONG when aggregate conviction score >= bullish_threshold
    - Exits to CASH when aggregate conviction score <= bearish_threshold
    - Operates with strict look-ahead bias prevention via M3.2 event loop.
    """
    def __init__(
        self,
        bullish_threshold: float = 0.25,
        bearish_threshold: float = -0.15,
        allocation_pct: float = 0.95,
        selected_factors: Optional[List[str]] = None,
    ):
        params = {
            "bullish_threshold": bullish_threshold,
            "bearish_threshold": bearish_threshold,
            "allocation_pct": allocation_pct,
            "selected_factors": selected_factors or [],
        }
        super().__init__(name="quant_signal_composite", params=params)
        self.bullish_threshold = bullish_threshold
        self.bearish_threshold = bearish_threshold
        self.allocation_pct = Decimal(str(allocation_pct))
        self.selected_factors = selected_factors

    def on_bar(self, bar: CanonicalBar, ctx: StrategyContext) -> List[OrderRequest]:
        # Quant engine strictly evaluates only history available up to this bar close
        if len(ctx.history) < 25:
            return []

        batch = quant_engine.compute_signals(
            symbol=bar.symbol,
            bars=ctx.history,
            factors=self.selected_factors,
        )

        pos = ctx.get_position(bar.symbol)
        orders: List[OrderRequest] = []

        # Bullish conviction entry
        if batch.composite_score >= self.bullish_threshold:
            if pos.quantity == Decimal("0") and ctx.cash > Decimal("100.00"):
                capital_to_use = ctx.cash * self.allocation_pct
                qty = round(capital_to_use / bar.close, 5)
                if qty > Decimal("0"):
                    orders.append(
                        OrderRequest(
                            symbol=bar.symbol,
                            side=OrderSide.BUY,
                            order_type=OrderType.MARKET,
                            quantity=qty,
                        )
                    )

        # Bearish conviction exit
        elif batch.composite_score <= self.bearish_threshold:
            if pos.quantity > Decimal("0"):
                orders.append(
                    OrderRequest(
                        symbol=bar.symbol,
                        side=OrderSide.SELL,
                        order_type=OrderType.MARKET,
                        quantity=pos.quantity,
                    )
                )

        return orders


# Register strategy with StrategyRegistry
StrategyRegistry.register(
    name="quant_signal_composite",
    strategy_cls=QuantSignalStrategy,
    description="Multi-factor quantitative consensus strategy combining trend, momentum, volatility, volume, and mean-reversion.",
    is_multi_asset=False,
    default_params={
        "bullish_threshold": 0.25,
        "bearish_threshold": -0.15,
        "allocation_pct": 0.95,
    },
)
