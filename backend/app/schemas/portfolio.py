from __future__ import annotations
import uuid
from decimal import Decimal
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.market import MarketType, OrderSide, OrderType


class PortfolioCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)
    base_currency: str = Field(default="USD", min_length=3, max_length=10)
    initial_cash: Decimal = Field(default=Decimal("100000.00"), gt=0)


class PositionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    symbol: str
    market_type: MarketType
    quantity: Decimal
    average_entry_price: Decimal
    current_price: Decimal
    market_value: Optional[Decimal] = None
    unrealized_pnl: Optional[Decimal] = None


class PaperTradeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    portfolio_id: uuid.UUID
    symbol: str
    market_type: MarketType
    side: OrderSide
    quantity: Decimal
    price: Decimal
    fee: Decimal
    slippage: Decimal
    total_cost: Decimal
    realized_pnl: Optional[Decimal] = None
    thesis_id: Optional[uuid.UUID] = None
    executed_at: datetime


class PortfolioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: Optional[str] = None
    base_currency: str
    initial_cash: Decimal
    cash_balance: Decimal
    high_water_mark: Decimal = Decimal("0.00")
    total_equity: Optional[Decimal] = None
    unrealized_pnl: Optional[Decimal] = None
    drawdown_pct: Optional[float] = None
    is_active: bool
    created_at: datetime
    positions: List[PositionRead] = []


class OrderCreate(BaseModel):
    portfolio_id: uuid.UUID
    symbol: str
    market_type: MarketType
    side: OrderSide
    order_type: OrderType
    quantity: Decimal = Field(gt=0)
    limit_price: Optional[Decimal] = None
    thesis_id: Optional[uuid.UUID] = None
