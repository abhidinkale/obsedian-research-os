from __future__ import annotations
from enum import Enum
from decimal import Decimal
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from app.schemas.market import MarketType, OrderSide


class QuotingStatus(str, Enum):
    ACTIVE = "ACTIVE"
    THROTTLED = "THROTTLED"
    KILL_SWITCH_ACTIVE = "KILL_SWITCH_ACTIVE"
    HALTED = "HALTED"


class ArbitrageAction(str, Enum):
    BUY_BASKET_SELL_COMPONENTS = "BUY_BASKET_SELL_COMPONENTS"
    SELL_BASKET_BUY_COMPONENTS = "SELL_BASKET_BUY_COMPONENTS"
    NO_ARBITRAGE = "NO_ARBITRAGE"


class OrderBookLevel(BaseModel):
    """Single price level in an L2 order book."""
    model_config = ConfigDict(from_attributes=True)

    price: Decimal = Field(..., gt=0, description="Price at this order book level")
    quantity: Decimal = Field(..., gt=0, description="Available liquidity quantity at this level")


class OrderBookDepth(BaseModel):
    """
    Normalized Level-2 Order Book Snapshot.
    Bids are sorted descending (highest buying price first).
    Asks are sorted ascending (lowest selling price first).
    """
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    market_type: MarketType = MarketType.CRYPTO
    bids: List[OrderBookLevel] = Field(default_factory=list, description="Bids sorted descending by price")
    asks: List[OrderBookLevel] = Field(default_factory=list, description="Asks sorted ascending by price")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def best_bid(self) -> Optional[Decimal]:
        return self.bids[0].price if self.bids else None

    @property
    def best_ask(self) -> Optional[Decimal]:
        return self.asks[0].price if self.asks else None

    @property
    def mid_price(self) -> Optional[Decimal]:
        if self.best_bid is not None and self.best_ask is not None:
            return (self.best_bid + self.best_ask) / Decimal("2")
        return self.best_bid or self.best_ask

    @property
    def spread(self) -> Optional[Decimal]:
        if self.best_bid is not None and self.best_ask is not None:
            return self.best_ask - self.best_bid
        return None

    @property
    def spread_bps(self) -> Optional[float]:
        if self.spread is not None and self.mid_price and self.mid_price > Decimal("0"):
            return float((self.spread / self.mid_price) * Decimal("10000"))
        return None

    @property
    def order_book_imbalance(self) -> float:
        """
        Calculates top-of-book volume imbalance:
        (bid_qty - ask_qty) / (bid_qty + ask_qty), bounded in [-1.0, 1.0].
        """
        if not self.bids or not self.asks:
            return 0.0
        bid_vol = self.bids[0].quantity
        ask_vol = self.asks[0].quantity
        total_vol = bid_vol + ask_vol
        if total_vol == Decimal("0"):
            return 0.0
        return float((bid_vol - ask_vol) / total_vol)

    @property
    def micro_price(self) -> Optional[Decimal]:
        """
        Volume-weighted mid price (micro-price):
        (bid_qty * ask_price + ask_qty * bid_price) / (bid_qty + ask_qty)
        """
        if not self.bids or not self.asks:
            return self.mid_price
        bid_price = self.bids[0].price
        bid_qty = self.bids[0].quantity
        ask_price = self.asks[0].price
        ask_qty = self.asks[0].quantity
        total_qty = bid_qty + ask_qty
        if total_qty == Decimal("0"):
            return self.mid_price
        return (bid_qty * ask_price + ask_qty * bid_price) / total_qty

    @model_validator(mode="after")
    def validate_book_integrity(self) -> OrderBookDepth:
        if self.bids and self.asks:
            if self.bids[0].price >= self.asks[0].price:
                raise ValueError(
                    f"Crossed or locked order book: best_bid ({self.bids[0].price}) "
                    f"cannot be >= best_ask ({self.asks[0].price})."
                )
        return self


class MarketMakingQuote(BaseModel):
    """
    Two-sided market making quote generated around reservation/fair price
    with inventory-skew adjustment.
    """
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    bid_price: Decimal = Field(..., gt=0)
    bid_quantity: Decimal = Field(..., gt=0)
    ask_price: Decimal = Field(..., gt=0)
    ask_quantity: Decimal = Field(..., gt=0)
    fair_price: Decimal = Field(..., gt=0, description="Calculated reservation or micro-price")
    mid_price: Decimal = Field(..., gt=0, description="Raw order book mid price")
    spread_bps: float = Field(..., ge=0, description="Quoted spread in basis points")
    inventory_skew_offset: Decimal = Field(
        default=Decimal("0"),
        description="Price shift applied to center quotes based on current inventory",
    )
    current_inventory: Decimal = Field(default=Decimal("0"))
    inventory_limit: Decimal = Field(default=Decimal("10.0"))
    status: QuotingStatus = QuotingStatus.ACTIVE
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    diagnostics: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_quote_integrity(self) -> MarketMakingQuote:
        if self.bid_price >= self.ask_price:
            raise ValueError(
                f"Quoted bid price ({self.bid_price}) cannot be >= ask price ({self.ask_price})."
            )
        return self


class BasketComponent(BaseModel):
    """Component instrument inside an ETF or synthetic index basket."""
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    weight: Decimal = Field(..., gt=0, description="Units or weighting multiplier of the component per basket unit")
    current_price: Decimal = Field(..., gt=0, description="Current price of the component asset")


class BasketArbitrageOpportunity(BaseModel):
    """
    Detected mispricing between an ETF/basket asset and the sum of its underlying components.
    Replicates Jane Street's core ETC basket arbitrage strategy.
    """
    model_config = ConfigDict(from_attributes=True)

    basket_symbol: str
    components: List[BasketComponent]
    basket_market_price: Decimal = Field(..., gt=0)
    synthetic_nav: Decimal = Field(..., gt=0, description="Net Asset Value = sum(weight_i * price_i)")
    mispricing_bps: float = Field(..., description="Spread in bps between basket price and synthetic NAV")
    net_profit_bps: float = Field(..., description="Estimated net profit in bps after deducting fees and slippage")
    action: ArbitrageAction
    recommended_basket_quantity: Decimal = Field(default=Decimal("1.0"), gt=0)
    confidence: float = Field(..., ge=0.0, le=1.0)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    explanation: str


class GuardianRiskAssessment(BaseModel):
    """
    24/7 Agentic Guardian risk audit.
    Monitors adverse selection, inventory boundaries, and market volatility
    to activate circuit-breaker kill switches when conditions turn toxic.
    """
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    status: QuotingStatus
    action: str = Field(..., description="PROCEED, WIDEN_SPREADS, or CANCEL_ALL_QUOTES")
    adverse_selection_bps: float = Field(..., description="Post-trade slippage against our quotes")
    market_volatility_pct: float = Field(..., description="Rolling volatility estimate")
    inventory_utilization_pct: float = Field(..., ge=0.0, description="Current inventory as % of max limit")
    consecutive_one_sided_fills: int = Field(default=0)
    kill_switch_triggered: bool = False
    reasons: List[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SimulationConfig(BaseModel):
    """Configuration for a high-frequency market making simulation session."""
    symbol: str = "BTC/USDT"
    market_type: MarketType = MarketType.CRYPTO
    initial_cash: Decimal = Decimal("100000.00")
    initial_inventory: Decimal = Decimal("0")
    inventory_limit: Decimal = Decimal("5.0")
    tick_size: Decimal = Decimal("0.01")
    lot_size: Decimal = Decimal("0.01")
    base_spread_bps: float = 10.0
    risk_aversion: float = 0.5
    volatility: float = 0.02
    num_ticks: int = Field(default=100, ge=10, le=5000)
    adverse_flow_probability: float = Field(default=0.20, ge=0.0, le=1.0)


class SimulationTickResult(BaseModel):
    tick: int
    mid_price: Decimal
    fair_price: Decimal
    quoted_bid: Decimal
    quoted_ask: Decimal
    inventory: Decimal
    cash: Decimal
    portfolio_value: Decimal
    trades_executed: int
    quoting_status: QuotingStatus


class SimulationSummary(BaseModel):
    """Performance telemetry from a completed market making simulation session."""
    symbol: str
    total_ticks: int
    total_trades: int
    buy_fills: int
    sell_fills: int
    initial_capital: Decimal
    final_portfolio_value: Decimal
    net_pnl: Decimal
    return_pct: float
    sharpe_ratio: float
    max_drawdown_pct: float
    final_inventory: Decimal
    max_inventory_reached: Decimal
    kill_switch_triggers: int
    ticks: List[SimulationTickResult] = Field(default_factory=list)
