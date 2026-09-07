from __future__ import annotations
from enum import Enum
from decimal import Decimal
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict, model_validator, field_validator
from app.schemas.market import MarketType, AssetClass


class Timeframe(str, Enum):
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"
    W1 = "1w"

    @property
    def seconds(self) -> int:
        mapping = {
            "1m": 60,
            "5m": 300,
            "15m": 900,
            "1h": 3600,
            "4h": 14400,
            "1d": 86400,
            "1w": 604800,
        }
        return mapping[self.value]

    @property
    def is_intraday(self) -> bool:
        return self in (Timeframe.M1, Timeframe.M5, Timeframe.M15, Timeframe.H1, Timeframe.H4)


def validate_utc_timestamp(dt: datetime, field_name: str = "timestamp") -> datetime:
    """
    Enforces strict timezone-awareness in UTC.
    Rejects naive datetimes without silently guessing or converting.
    """
    if dt is None:
        raise ValueError(f"{field_name} must not be None.")
    if dt.tzinfo is None:
        raise ValueError(f"{field_name} must be timezone-aware (UTC). Naive datetimes are strictly rejected.")
    offset = dt.utcoffset()
    if offset is not None and offset.total_seconds() != 0:
        raise ValueError(f"{field_name} must have UTC offset (+00:00). Found offset: {offset}.")
    return dt


class DataProvenance(BaseModel):
    """
    Traceability record for every piece of market data ingested.
    """
    model_config = ConfigDict(from_attributes=True)

    provider: str = Field(..., description="Provider identifier, e.g. BINANCE_PUBLIC, SANDBOX")
    source: str = Field(..., description="Ingestion mechanism, e.g. REST_API_TICKER, REST_API_KLINES")
    retrieved_at: datetime = Field(..., description="Timestamp in UTC when data was ingested by OBSEDIAN")
    source_timestamp: datetime = Field(..., description="Timestamp in UTC reported by the source/exchange")
    data_version: Optional[str] = Field(None, description="Schema or feed protocol version")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Raw provider headers or status")

    @field_validator("retrieved_at", "source_timestamp", mode="after")
    @classmethod
    def check_utc(cls, v: datetime, info) -> datetime:
        return validate_utc_timestamp(v, info.field_name)


class Instrument(BaseModel):
    """
    Canonical, market-agnostic representation of a financial instrument.
    """
    model_config = ConfigDict(from_attributes=True)

    symbol: str = Field(..., description="Canonical ticker symbol (e.g. AAPL, RELIANCE.NS, BTC/USDT)")
    market_type: MarketType = Field(..., description="INDIA, US, or CRYPTO")
    asset_class: AssetClass = Field(..., description="EQUITY, CRYPTO, ETF, COMMODITY")
    base_currency: str = Field(..., description="Settlement currency (INR, USD, USDT)")
    name: Optional[str] = Field(None, description="Full instrument company or token name")
    tick_size: Decimal = Field(default=Decimal("0.01"), gt=0, description="Minimum price movement")
    lot_size: Decimal = Field(default=Decimal("1.0"), gt=0, description="Minimum order quantity increment")
    is_tradable: bool = Field(default=True, description="Whether paper orders can be placed")
    extra_metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        clean = v.strip().upper()
        if not clean:
            raise ValueError("Instrument symbol cannot be empty.")
        return clean


class CanonicalQuote(BaseModel):
    """
    Canonical real-time quote snapshot with strict price integrity and data provenance.
    """
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    market_type: MarketType
    bid: Decimal = Field(..., gt=0, description="Best available buying price (must be > 0)")
    ask: Decimal = Field(..., gt=0, description="Best available selling price (must be > 0)")
    last_price: Decimal = Field(..., gt=0, description="Most recent executed trade price (must be > 0)")
    volume_24h: Optional[Decimal] = Field(None, ge=0, description="24-hour volume in base asset (>= 0)")
    high_24h: Optional[Decimal] = Field(None, gt=0, description="Actual 24h high price reported by exchange")
    low_24h: Optional[Decimal] = Field(None, gt=0, description="Actual 24h low price reported by exchange")
    timestamp: datetime = Field(..., description="Exchange source timestamp in UTC")
    provenance: DataProvenance

    @field_validator("timestamp", mode="after")
    @classmethod
    def check_timestamp(cls, v: datetime) -> datetime:
        return validate_utc_timestamp(v, "timestamp")

    @model_validator(mode="after")
    def validate_quote_integrity(self) -> CanonicalQuote:
        if self.ask < self.bid:
            raise ValueError(f"Crossed market: ask price ({self.ask}) cannot be strictly less than bid price ({self.bid}).")

        if self.high_24h is not None and self.low_24h is not None:
            if self.high_24h < self.low_24h:
                raise ValueError(f"high_24h ({self.high_24h}) cannot be less than low_24h ({self.low_24h}).")

        return self


class CanonicalBar(BaseModel):
    """
    Canonical OHLCV Bar with strict pricing integrity and data provenance.
    """
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    market_type: MarketType
    timeframe: Timeframe
    open: Decimal = Field(..., gt=0, description="Opening price of the bar (> 0)")
    high: Decimal = Field(..., gt=0, description="Highest price during bar period (> 0)")
    low: Decimal = Field(..., gt=0, description="Lowest price during bar period (> 0)")
    close: Decimal = Field(..., gt=0, description="Closing price of the bar (> 0)")
    volume: Decimal = Field(..., ge=0, description="Trading volume during the bar (>= 0)")
    timestamp: datetime = Field(..., description="Start timestamp of the bar period in UTC")
    provenance: DataProvenance

    @field_validator("timestamp", mode="after")
    @classmethod
    def check_timestamp(cls, v: datetime) -> datetime:
        return validate_utc_timestamp(v, "timestamp")

    @model_validator(mode="after")
    def validate_ohlc_relationships(self) -> CanonicalBar:
        if self.high < self.low:
            raise ValueError(f"High price ({self.high}) cannot be lower than Low price ({self.low}).")
        if self.high < self.open:
            raise ValueError(f"High price ({self.high}) cannot be lower than Open price ({self.open}).")
        if self.high < self.close:
            raise ValueError(f"High price ({self.high}) cannot be lower than Close price ({self.close}).")

        if self.low > self.open:
            raise ValueError(f"Low price ({self.low}) cannot be greater than Open price ({self.open}).")
        if self.low > self.close:
            raise ValueError(f"Low price ({self.low}) cannot be greater than Close price ({self.close}).")

        return self


class MarketSnapshot(BaseModel):
    """
    Comprehensive snapshot aggregating instrument state, latest quote, and session status.
    All pricing metrics (high_24h, low_24h, volume_24h) are populated directly from real market data.
    """
    model_config = ConfigDict(from_attributes=True)

    instrument: Instrument
    quote: CanonicalQuote
    current_session: str
    is_open: bool
    high_24h: Optional[Decimal] = None
    low_24h: Optional[Decimal] = None
    volume_24h: Optional[Decimal] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("timestamp", mode="after")
    @classmethod
    def check_timestamp(cls, v: datetime) -> datetime:
        return validate_utc_timestamp(v, "timestamp")
