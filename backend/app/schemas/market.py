from __future__ import annotations
from enum import Enum
from decimal import Decimal
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class MarketType(str, Enum):
    INDIA = "INDIA"      # Indian Equities (NSE / BSE)
    US = "US"            # US Equities (NYSE / NASDAQ)
    CRYPTO = "CRYPTO"    # 24/7 Digital Assets (Spot & Perpetuals)


class AssetClass(str, Enum):
    EQUITY = "EQUITY"
    CRYPTO = "CRYPTO"
    ETF = "ETF"
    COMMODITY = "COMMODITY"


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_LOSS = "STOP_LOSS"


class Instrument(BaseModel):
    symbol: str
    market_type: MarketType
    asset_class: AssetClass
    base_currency: str
    name: Optional[str] = None
    tick_size: Decimal = Decimal("0.01")
    lot_size: Decimal = Decimal("1.0")
    is_tradable: bool = True


class CanonicalQuote(BaseModel):
    symbol: str
    market_type: MarketType
    bid: Decimal
    ask: Decimal
    last_price: Decimal
    timestamp: datetime
    volume_24h: Optional[Decimal] = None


class CanonicalBar(BaseModel):
    symbol: str
    market_type: MarketType
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    timestamp: datetime


class MarketAdapterInfo(BaseModel):
    market_type: MarketType
    display_name: str
    base_currency: str
    is_open: bool
    current_session: str
    trading_hours_description: str
    features: List[str]
    exchange_identifiers: List[str]
