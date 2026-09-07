from __future__ import annotations
import uuid
from decimal import Decimal
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.market import MarketType, OrderSide, OrderType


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


class PortfolioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: Optional[str] = None
    base_currency: str
    initial_cash: Decimal
    cash_balance: Decimal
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
