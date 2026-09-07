from __future__ import annotations
from abc import ABC, abstractmethod
from decimal import Decimal
from datetime import datetime
from typing import List, Dict, Any, Optional, Type
from app.schemas.market_data import CanonicalBar
from app.schemas.backtest import (
    OrderRequest,
    OrderSide,
    OrderType,
    PositionSnapshot,
    StrategyMetadata,
)
from app.engines.backtest.portfolio import SimulatedPortfolio


class StrategyContext:
    """
    Look-ahead proof context passed to single-asset strategy hooks.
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


class MultiAssetStrategyContext:
    """
    Look-ahead proof context passed to multi-asset strategies on each synchronized timestamp.
    Exposes all synchronized active bars, partitioned history per symbol, and portfolio state.
    """
    def __init__(
        self,
        timestamp: datetime,
        current_bars: Dict[str, CanonicalBar],
        history_by_symbol: Dict[str, List[CanonicalBar]],
        portfolio: SimulatedPortfolio,
    ):
        self.timestamp = timestamp
        self.current_bars = current_bars
        self.history_by_symbol = history_by_symbol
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

    def get_active_positions(self) -> Dict[str, PositionSnapshot]:
        return {
            sym: pos.to_snapshot()
            for sym, pos in self._portfolio.positions.items()
            if pos.quantity > Decimal("0")
        }


class BaseStrategy(ABC):
    """
    Abstract base class for all backtesting strategies.
    Decoupled from execution mechanics, accounting, and data ingestion.
    Supports both single-asset and synchronized multi-asset historical replays.
    """
    def __init__(self, name: str, params: Optional[Dict[str, Any]] = None):
        self.name = name
        self.params = params or {}

    def on_bar(self, bar: CanonicalBar, ctx: StrategyContext) -> List[OrderRequest]:
        """
        Invoked on each historical bar in a single-asset replay.
        Override this for single-asset strategies.
        """
        return []

    def on_bars(
        self,
        bars: Dict[str, CanonicalBar],
        ctx: MultiAssetStrategyContext,
    ) -> List[OrderRequest]:
        """
        Invoked on each synchronized timestep in a multi-asset replay.
        Default implementation delegates to `on_bar` for each individual symbol,
        allowing any single-asset strategy to run across multiple symbols automatically.
        """
        orders: List[OrderRequest] = []
        for symbol, bar in bars.items():
            sym_history = ctx.history_by_symbol.get(symbol, [])
            single_ctx = StrategyContext(
                current_bar=bar,
                history=sym_history,
                portfolio=ctx._portfolio,
            )
            sub_orders = self.on_bar(bar, single_ctx)
            orders.extend(sub_orders)
        return orders


class BuyAndHoldStrategy(BaseStrategy):
    """
    Benchmark strategy: Buys on the first available bar and holds to the end.
    """
    def __init__(self, allocation_pct: Decimal = Decimal("0.95")):
        super().__init__(name="buy_and_hold", params={"allocation_pct": float(allocation_pct)})
        self.allocation_pct = Decimal(str(allocation_pct))
        self._invested_symbols: set = set()

    def on_bar(self, bar: CanonicalBar, ctx: StrategyContext) -> List[OrderRequest]:
        if bar.symbol not in self._invested_symbols and ctx.cash > Decimal("100"):
            self._invested_symbols.add(bar.symbol)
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


class MultiAssetEqualWeightRebalanceStrategy(BaseStrategy):
    """
    Synchronized Multi-Asset Equal-Weight Rebalancing Strategy:
    - Maintains equal target weight (e.g. 50% BTC / 50% ETH)
    - Rebalances every `rebalance_days` or when allocation drift exceeds `drift_threshold_pct`
    - Rebalances sells first to free cash, then executes buys
    """
    def __init__(
        self,
        symbols: Optional[List[str]] = None,
        rebalance_days: int = 14,
        drift_threshold_pct: float = 0.05,
    ):
        params = {
            "symbols": symbols or ["BTC/USDT", "ETH/USDT"],
            "rebalance_days": rebalance_days,
            "drift_threshold_pct": drift_threshold_pct,
        }
        super().__init__(name="multi_asset_equal_weight", params=params)
        self.target_symbols = [s.strip().upper() for s in (symbols or ["BTC/USDT", "ETH/USDT"])]
        self.rebalance_days = rebalance_days
        self.drift_threshold_pct = Decimal(str(drift_threshold_pct))
        self._bar_count = 0

    def on_bars(
        self,
        bars: Dict[str, CanonicalBar],
        ctx: MultiAssetStrategyContext,
    ) -> List[OrderRequest]:
        self._bar_count += 1
        available_symbols = [s for s in self.target_symbols if s in bars]
        if not available_symbols:
            return []

        # Target weight per asset
        target_weight = Decimal("0.95") / Decimal(str(len(available_symbols)))
        total_equity = ctx.total_equity

        is_initial = all(ctx.get_position(s).quantity == Decimal("0") for s in available_symbols)
        is_periodic = (self._bar_count % self.rebalance_days == 0)

        # Check drift
        has_drift = False
        for s in available_symbols:
            pos = ctx.get_position(s)
            val = pos.quantity * bars[s].close
            current_weight = val / total_equity if total_equity > Decimal("0") else Decimal("0")
            if abs(current_weight - target_weight) > self.drift_threshold_pct:
                has_drift = True
                break

        if not (is_initial or is_periodic or has_drift):
            return []

        sell_orders: List[OrderRequest] = []
        buy_orders: List[OrderRequest] = []

        # Calculate target dollar value per asset
        target_dollars_per_asset = total_equity * target_weight

        for s in available_symbols:
            bar = bars[s]
            pos = ctx.get_position(s)
            current_val = pos.quantity * bar.close
            diff = target_dollars_per_asset - current_val

            if diff < Decimal("-50.00"):
                # Over-weight: SELL excess
                sell_qty = abs(diff) / bar.close
                sell_qty = min(sell_qty, pos.quantity)
                sell_qty = round(sell_qty, 5)
                if sell_qty > Decimal("0"):
                    sell_orders.append(
                        OrderRequest(
                            symbol=s,
                            side=OrderSide.SELL,
                            order_type=OrderType.MARKET,
                            quantity=sell_qty,
                        )
                    )
            elif diff > Decimal("50.00"):
                # Under-weight: BUY deficit
                buy_qty = round(diff / bar.close, 5)
                if buy_qty > Decimal("0"):
                    buy_orders.append(
                        OrderRequest(
                            symbol=s,
                            side=OrderSide.BUY,
                            order_type=OrderType.MARKET,
                            quantity=buy_qty,
                        )
                    )

        # Execute Sells before Buys to ensure cash is available
        return sell_orders + buy_orders


class MultiAssetMomentumStrategy(BaseStrategy):
    """
    Relative Momentum Rotation Strategy:
    - Compares rolling performance of universe assets over `lookback_period`
    - Allocates 95% of equity to the asset with highest positive return
    - If all assets have negative returns, rotates 100% to Cash
    """
    def __init__(
        self,
        symbols: Optional[List[str]] = None,
        lookback_period: int = 14,
    ):
        params = {
            "symbols": symbols or ["BTC/USDT", "ETH/USDT"],
            "lookback_period": lookback_period,
        }
        super().__init__(name="multi_asset_momentum", params=params)
        self.target_symbols = [s.strip().upper() for s in (symbols or ["BTC/USDT", "ETH/USDT"])]
        self.lookback_period = lookback_period

    def on_bars(
        self,
        bars: Dict[str, CanonicalBar],
        ctx: MultiAssetStrategyContext,
    ) -> List[OrderRequest]:
        # Ensure all target assets have at least lookback_period history
        returns: Dict[str, Decimal] = {}
        for s in self.target_symbols:
            hist = ctx.history_by_symbol.get(s, [])
            if len(hist) < self.lookback_period:
                return []
            p_start = hist[-self.lookback_period].close
            p_end = hist[-1].close
            ret = (p_end - p_start) / p_start
            returns[s] = ret

        # Find best performing asset
        best_symbol = max(returns, key=returns.get)
        best_return = returns[best_symbol]

        orders: List[OrderRequest] = []
        active_positions = ctx.get_active_positions()

        if best_return > Decimal("0"):
            # Sell any assets that are not the leader
            for held_sym, pos in active_positions.items():
                if held_sym != best_symbol and pos.quantity > Decimal("0"):
                    orders.append(
                        OrderRequest(
                            symbol=held_sym,
                            side=OrderSide.SELL,
                            order_type=OrderType.MARKET,
                            quantity=pos.quantity,
                        )
                    )

            # Buy leader if not already fully held
            leader_pos = ctx.get_position(best_symbol)
            leader_price = bars[best_symbol].close
            leader_val = leader_pos.quantity * leader_price
            target_val = ctx.total_equity * Decimal("0.95")

            if target_val - leader_val > Decimal("100.00") and ctx.cash > Decimal("100.00"):
                capital_to_use = min(ctx.cash * Decimal("0.95"), target_val - leader_val)
                qty = round(capital_to_use / leader_price, 5)
                if qty > Decimal("0"):
                    orders.append(
                        OrderRequest(
                            symbol=best_symbol,
                            side=OrderSide.BUY,
                            order_type=OrderType.MARKET,
                            quantity=qty,
                        )
                    )
        else:
            # Liquidate all positions to cash during market-wide downtrend
            for held_sym, pos in active_positions.items():
                if pos.quantity > Decimal("0"):
                    orders.append(
                        OrderRequest(
                            symbol=held_sym,
                            side=OrderSide.SELL,
                            order_type=OrderType.MARKET,
                            quantity=pos.quantity,
                        )
                    )

        return orders


# ------------------------------------------------------------------------------
# Strategy Registry
# ------------------------------------------------------------------------------

class StrategyRegistry:
    """
    Central registry for backtest strategies.
    Allows dynamic registration, introspection, and instantiation by name.
    """
    _strategies: Dict[str, Type[BaseStrategy]] = {}
    _metadata: Dict[str, StrategyMetadata] = {}

    @classmethod
    def register(
        cls,
        name: str,
        strategy_cls: Type[BaseStrategy],
        description: str,
        is_multi_asset: bool = False,
        default_params: Optional[Dict[str, Any]] = None,
    ) -> None:
        clean_name = name.strip().lower()
        cls._strategies[clean_name] = strategy_cls
        cls._metadata[clean_name] = StrategyMetadata(
            name=clean_name,
            description=description,
            is_multi_asset=is_multi_asset,
            parameters=default_params or {},
        )

    @classmethod
    def get(cls, name: str, **params) -> BaseStrategy:
        clean_name = name.strip().lower()
        strategy_cls = cls._strategies.get(clean_name)
        if not strategy_cls:
            raise ValueError(f"Strategy '{name}' not found in registry. Available: {list(cls._strategies.keys())}")
        return strategy_cls(**params)

    @classmethod
    def list_strategies(cls) -> List[StrategyMetadata]:
        return list(cls._metadata.values())


# Register core built-in strategies
StrategyRegistry.register(
    name="buy_and_hold",
    strategy_cls=BuyAndHoldStrategy,
    description="Benchmark strategy buying on initial bar and holding throughout replay window.",
    is_multi_asset=False,
    default_params={"allocation_pct": 0.95},
)

StrategyRegistry.register(
    name="sma_crossover",
    strategy_cls=SMACrossoverStrategy,
    description="Moving average crossover strategy (Fast SMA vs Slow SMA).",
    is_multi_asset=False,
    default_params={"fast_period": 5, "slow_period": 20, "allocation_pct": 0.95},
)

StrategyRegistry.register(
    name="multi_asset_equal_weight",
    strategy_cls=MultiAssetEqualWeightRebalanceStrategy,
    description="Synchronized multi-asset portfolio with periodic equal-weight rebalancing.",
    is_multi_asset=True,
    default_params={"rebalance_days": 14, "drift_threshold_pct": 0.05},
)

StrategyRegistry.register(
    name="multi_asset_momentum",
    strategy_cls=MultiAssetMomentumStrategy,
    description="Relative momentum rotation across target assets with cash protection.",
    is_multi_asset=True,
    default_params={"lookback_period": 14},
)
