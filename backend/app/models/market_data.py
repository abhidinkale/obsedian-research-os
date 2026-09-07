from __future__ import annotations
import uuid
from decimal import Decimal
from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy import String, Numeric, Boolean, DateTime, ForeignKey, JSON, UniqueConstraint, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin


class MarketInstrument(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Canonical tradable instrument entity.
    """
    __tablename__ = "market_instruments"
    __table_args__ = (
        UniqueConstraint("symbol", "market_type", name="uq_instrument_symbol_market"),
    )

    symbol: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    market_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # INDIA, US, CRYPTO
    asset_class: Mapped[str] = mapped_column(String(20), nullable=False)  # EQUITY, CRYPTO, ETF
    name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    base_currency: Mapped[str] = mapped_column(String(10), nullable=False)
    tick_size: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("0.01"), nullable=False)
    lot_size: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("1.0"), nullable=False)
    is_tradable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    extra_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    # Relationships
    bars: Mapped[List[MarketBar]] = relationship(
        "MarketBar", back_populates="instrument", cascade="all, delete-orphan"
    )
    latest_quote: Mapped[Optional[MarketQuoteLatest]] = relationship(
        "MarketQuoteLatest", back_populates="instrument", uselist=False, cascade="all, delete-orphan"
    )


class MarketBar(Base, UUIDPrimaryKeyMixin):
    """
    Normalized OHLCV historical time-series bars.
    Indexed and unique-constrained to prevent duplicates and enable rapid queries.
    """
    __tablename__ = "market_bars"
    __table_args__ = (
        UniqueConstraint("instrument_id", "timeframe", "timestamp", name="uq_bar_instrument_timeframe_timestamp"),
        Index("ix_bars_lookup", "instrument_id", "timeframe", "timestamp"),
    )

    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("market_instruments.id", ondelete="CASCADE"),
        nullable=False,
    )
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # 1m, 5m, 1h, 1d
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    open: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    volume: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)

    # Provenance tracking
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    instrument: Mapped[MarketInstrument] = relationship("MarketInstrument", back_populates="bars")


class MarketQuoteLatest(Base, UUIDPrimaryKeyMixin):
    """
    Current quote state cache table in PostgreSQL.
    """
    __tablename__ = "market_quotes_latest"

    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("market_instruments.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    bid: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    ask: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    last_price: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    volume_24h: Mapped[Optional[Decimal]] = mapped_column(Numeric(24, 8), nullable=True)
    high_24h: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)
    low_24h: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Provenance
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    instrument: Mapped[MarketInstrument] = relationship("MarketInstrument", back_populates="latest_quote")
