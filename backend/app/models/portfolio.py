from __future__ import annotations
from decimal import Decimal
from datetime import datetime
from typing import List, Optional
from sqlalchemy import String, Numeric, ForeignKey, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin


class PaperPortfolio(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "paper_portfolios"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    base_currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    initial_cash: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    cash_balance: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    high_water_mark: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0.00"), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    # Positions associated with this portfolio
    positions: Mapped[List[PaperPosition]] = relationship(
        "PaperPosition", back_populates="portfolio", cascade="all, delete-orphan", lazy="selectin"
    )

    # Executed trades associated with this portfolio
    trades: Mapped[List[PaperTrade]] = relationship(
        "PaperTrade", back_populates="portfolio", cascade="all, delete-orphan", order_by="desc(PaperTrade.executed_at)", lazy="selectin"
    )


class PaperPosition(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "paper_positions"

    portfolio_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("paper_portfolios.id", ondelete="CASCADE"),
        nullable=False,
    )
    symbol: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    market_type: Mapped[str] = mapped_column(String(20), nullable=False)  # INDIA, US, CRYPTO
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    average_entry_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    current_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)

    portfolio: Mapped[PaperPortfolio] = relationship(
        "PaperPortfolio", back_populates="positions"
    )


class PaperTrade(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Immutable ledger of executed paper trade fills with transaction cost attribution."""
    __tablename__ = "paper_trades"

    portfolio_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("paper_portfolios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    thesis_id: Mapped[Optional[UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investment_theses.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    symbol: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    market_type: Mapped[str] = mapped_column(String(20), nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)  # BUY, SELL
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0.00"), nullable=False)
    slippage: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0.00"), nullable=False)
    total_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    realized_pnl: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4), nullable=True)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False, index=True)

    portfolio: Mapped[PaperPortfolio] = relationship(
        "PaperPortfolio", back_populates="trades"
    )
