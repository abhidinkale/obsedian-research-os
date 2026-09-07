from __future__ import annotations
from typing import Optional, List
from sqlalchemy import String, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin


class InvestmentThesis(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Stores structured research theses developed by autonomous agents."""
    __tablename__ = "investment_theses"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    market_type: Mapped[str] = mapped_column(String(20), nullable=False)  # INDIA, US, CRYPTO
    direction: Mapped[str] = mapped_column(String(10), nullable=False)  # BULLISH, BEARISH, NEUTRAL
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)  # DRAFT, ACTIVE, INVALIDATED, CLOSED
    target_horizon_days: Mapped[int] = mapped_column(default=90, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    falsification_criteria: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    arguments: Mapped[List[ThesisArgument]] = relationship(
        "ThesisArgument", back_populates="thesis", cascade="all, delete-orphan"
    )


class ThesisArgument(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Specific bull or bear arguments supporting an investment thesis."""
    __tablename__ = "thesis_arguments"

    thesis_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investment_theses.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_source: Mapped[str] = mapped_column(String(50), nullable=False)  # BULL_AGENT, BEAR_AGENT, QUANT_AGENT, etc.
    stance: Mapped[str] = mapped_column(String(10), nullable=False)  # BULL, BEAR
    content: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[float] = mapped_column(default=0.5, nullable=False)

    thesis: Mapped[InvestmentThesis] = relationship(
        "InvestmentThesis", back_populates="arguments"
    )
