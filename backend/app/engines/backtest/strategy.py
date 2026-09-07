from __future__ import annotations
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import List, Dict, Any, Optional
from app.schemas.market_data import CanonicalBar
from app.schemas.backtest import (
    OrderRequest,
    OrderSide,
    OrderType,
    PositionSnapshot,
)
from app.engines.backtest.portfolio import SimulatedPortfolio


class StrategyContext:
    """
    Look-ahead proof context passed to strategies on each bar.
    Provides current portfolio state and historical bars strictly up to current timestamp.
    """
    def __init__(
        self,
        current_bar: CanonicalBar,
        history: List[CanonicalBar],
        portfolio: SimulatedPortfolio,
    ):
        self.current_bar = current_bar
        # Strictly slice history to current time: strategy cannot access future bars
        self.history = history
        self._portfolio = portfolio

    @property
    def cash(self) -> Decimal:
        return self._portfolio.cash

    @property
    def total_equity(self) -> Decimal:
        return self._portfolio.equity_curve[-1].total_equity if self._portfolio.equity_curve else self._portfolio.cash

    def get_position(self, symbol: str) -> PositionSnapshot:
        clean = symbol.strip().upper()
        return self._portfolio.get_position(clean).to_snapshot()


class BaseStrategy(ABC):
    """
    Abstract base class for all backtesting strategies.
    Decoupled from execution mechanics, accounting, and data ingestion.
    """
    def __init__(self, name: str, params: Optional[Dict[str, Any]] = None):
        self.name = name
        self.params = params or {}

    @abstractmethod
    def on_bar(self, bar: CanonicalBar, ctx: StrategyContext) -> List[OrderRequest]:
        """
        Invoked on each historical bar.
        Returns a list of order requests to be executed.
        """
        pass


class SMACrossoverStrategy(BaseStrategy):
    """
    Classic Moving Average Crossover Strategy:
    - Long when Fast SMA crosses above Slow SMA
    - Exit long when Fast SMA crosses below Slow SMA
    """
    def __init__(
        self,
        fast_period: int = 5,
        slow_period: int = 20,
        allocation_pct: Decimal = Decimal("0.95"),
    ):
        super().__init__(
            name="sma_crossover",
            params={
                "fast_period": fast_period,
                "slow_period": slow_period,
                "allocation_pct": float(allocation_pct),
            },
        )
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.allocation_pct = Decimal(str(allocation_pct))

    def on_bar(self, bar: CanonicalBar, ctx: StrategyContext) -> List[OrderRequest]:
        if len(ctx.history) < self.slow_period:
            return []

        # Calculate fast and slow SMA on closing prices up to current bar
        closes = [b.close for b in ctx.history]
        fast_sma = sum(closes[-self.fast_period:]) / Decimal(str(self.fast_period))
        slow_sma = sum(closes[-self.slow_period:]) / Decimal(str(self.slow_period))

        # Previous bar SMAs to detect crossover
        prev_closes = closes[:-1]
        if len(prev_closes) < self.slow_period:
            return []

        prev_fast_sma = sum(prev_closes[-self.fast_period:]) / Decimal(str(self.fast_period))
        prev_slow_sma = sum(prev_closes[-self.slow_period:]) / Decimal(str(self.slow_period))

        pos = ctx.get_position(bar.symbol)
        orders: List[OrderRequest] = []

        # Bullish Crossover (Fast crosses above Slow) -> BUY
        if prev_fast_sma <= prev_slow_sma and fast_sma > slow_sma:
            if pos.quantity == Decimal("0") and ctx.cash > Decimal("100"):
                capital_to_use = ctx.cash * self.allocation_pct
                # Approximate quantity based on current close
                qty = capital_to_use / bar.close
                # Round to 5 decimal places for BTC
                qty = round(qty, 5)
                if qty > Decimal("0"):
                    orders.append(
                        OrderRequest(
                            symbol=bar.symbol,
                            side=OrderSide.BUY,
                            order_type=OrderType.MARKET,
                            quantity=qty,
                        )
                    )

        # Bearish Crossover (Fast crosses below Slow) -> EXIT LONG
        elif prev_fast_sma >= prev_slow_sma and fast_sma < slow_sma:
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


class BuyAndHoldStrategy(BaseStrategy):
    """
    Benchmark strategy: Buys on the first available bar and holds to the end.
    """
    def __init__(self, allocation_pct: Decimal = Decimal("0.95")):
        super().__init__(name="buy_and_hold", params={"allocation_pct": float(allocation_pct)})
        self.allocation_pct = Decimal(str(allocation_pct))
        self._invested = False

    def on_bar(self, bar: CanonicalBar, ctx: StrategyContext) -> List[OrderRequest]:
        if not self._invested and ctx.cash > Decimal("100"):
            self._invested = True
            capital_to_use = ctx.cash * self.allocation_pct
            qty = round(capital_to_use / bar.close, 5)
            if qty > Decimal("0"):
                return [
                    OrderRequest(
                        symbol=bar.symbol,
                        side=OrderSide.BUY,
                        order_type=OrderType.MARKET,
                        quantity=qty,
                    )
                ]
        return []
