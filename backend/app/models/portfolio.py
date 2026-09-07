from __future__ import annotations
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import String, Numeric, ForeignKey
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
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    # Positions associated with this portfolio
    positions: Mapped[List[PaperPosition]] = relationship(
        "PaperPosition", back_populates="portfolio", cascade="all, delete-orphan"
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
