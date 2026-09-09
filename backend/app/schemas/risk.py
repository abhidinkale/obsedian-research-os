from __future__ import annotations
import uuid
from decimal import Decimal
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.market import MarketType, OrderSide, OrderType


class RiskParameters(BaseModel):
    """Configurable risk parameters for portfolio allocation and guardrails."""
    model_config = ConfigDict(from_attributes=True)

    max_single_position_pct: float = Field(
        default=0.25,
        ge=0.01,
        le=1.0,
        description="Maximum capital allocation to any single instrument (e.g. 0.25 = 25%)",
    )
    max_gross_exposure_pct: float = Field(
        default=0.90,
        ge=0.10,
        le=1.0,
        description="Maximum total portfolio capital exposed to positions (e.g. 0.90 = 90%)",
    )
    min_cash_reserve_pct: float = Field(
        default=0.10,
        ge=0.0,
        le=0.90,
        description="Minimum cash buffer that must be preserved unallocated (e.g. 0.10 = 10%)",
    )
    max_portfolio_drawdown_pct: float = Field(
        default=0.15,
        ge=0.01,
        le=0.50,
        description="Portfolio drawdown threshold triggering circuit breaker de-risking (e.g. 0.15 = 15%)",
    )
    target_volatility_annualized: Optional[float] = Field(
        default=0.40,
        gt=0.0,
        description="Target annualized volatility threshold for volatility-adjusted position scaling",
    )
    circuit_breaker_active: bool = Field(
        default=False,
        description="Whether the circuit breaker is currently engaged due to trailing drawdown limit breach",
    )


class TargetAllocationItem(BaseModel):
    """Allocated position target for an individual asset."""
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    market_type: MarketType
    thesis_id: Optional[uuid.UUID] = None
    conviction_score: float = Field(ge=0.0, le=1.0)
    direction: str = Field(description="BULLISH, BEARISH, or NEUTRAL")
    raw_weight: float = Field(description="Unconstrained conviction-based weight")
    target_weight: float = Field(ge=0.0, le=1.0, description="Risk-constrained target weight")
    target_value: Decimal = Field(description="Target dollar allocation in base currency")
    risk_notes: List[str] = Field(default_factory=list, description="Audit log of risk adjustments/caps")


class PaperOrderPlan(BaseModel):
    """Planned rebalancing order generated to shift portfolio toward target allocation."""
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    market_type: MarketType
    side: OrderSide
    order_type: OrderType = OrderType.MARKET
    quantity: Decimal = Field(gt=0)
    estimated_price: Decimal = Field(gt=0)
    estimated_value: Decimal = Field(gt=0)
    thesis_id: Optional[uuid.UUID] = None
    reason: str = Field(description="Explanation of rebalance trade")


class TargetPortfolioPlan(BaseModel):
    """Complete portfolio allocation and rebalancing plan synthesized by Risk Engine."""
    model_config = ConfigDict(from_attributes=True)

    portfolio_id: uuid.UUID
    decision_timestamp: datetime
    total_equity: Decimal
    current_cash: Decimal
    target_cash_value: Decimal
    target_cash_weight: float = Field(ge=0.0, le=1.0)
    gross_exposure_pct: float = Field(ge=0.0, le=1.0)
    allocations: List[TargetAllocationItem] = Field(default_factory=list)
    rebalance_orders: List[PaperOrderPlan] = Field(default_factory=list)
    risk_summary: Dict[str, Any] = Field(default_factory=dict)
