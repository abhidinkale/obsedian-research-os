from __future__ import annotations
import uuid
from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Text, ForeignKey, Float, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin, UTCDateTime
from app.models.evidence import ResearchEvidenceModel


class InvestmentThesis(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Stores structured investment theses developed by autonomous agents or researchers.
    Explicitly links supporting (Bull), contradicting (Bear), and neutral (Context)
    research evidence records with mathematical conviction scoring and falsification tracking.
    """
    __tablename__ = "investment_theses"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    market_type: Mapped[str] = mapped_column(String(20), nullable=False)  # INDIA, US, CRYPTO
    direction: Mapped[str] = mapped_column(String(10), nullable=False, default="BULLISH")  # BULLISH, BEARISH, NEUTRAL
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", nullable=False, index=True)  # DRAFT, ACTIVE, INVALIDATED, CLOSED
    target_horizon_days: Mapped[int] = mapped_column(default=90, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    conviction_score: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    falsification_criteria: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    invalidation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    invalidated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)

    arguments: Mapped[List[ThesisArgument]] = relationship(
        "ThesisArgument", back_populates="thesis", cascade="all, delete-orphan", lazy="selectin", order_by="ThesisArgument.created_at"
    )
    evidence_links: Mapped[List[ThesisEvidenceLink]] = relationship(
        "ThesisEvidenceLink", back_populates="thesis", cascade="all, delete-orphan", lazy="selectin", order_by="ThesisEvidenceLink.created_at"
    )


class ThesisArgument(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Specific bull or bear arguments supporting an investment thesis."""
    __tablename__ = "thesis_arguments"

    thesis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investment_theses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agent_source: Mapped[str] = mapped_column(String(50), nullable=False)  # BULL_AGENT, BEAR_AGENT, QUANT_ENGINE, etc.
    stance: Mapped[str] = mapped_column(String(10), nullable=False)  # BULL, BEAR
    content: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[float] = mapped_column(default=0.5, nullable=False)

    thesis: Mapped[InvestmentThesis] = relationship(
        "InvestmentThesis", back_populates="arguments"
    )


class ThesisEvidenceLink(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Associates an investment thesis with a specific research evidence record and its role:
    SUPPORTING (Bull case), CONTRADICTING (Bear case), or NEUTRAL (Contextual/Baseline).
    """
    __tablename__ = "thesis_evidence_links"

    thesis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investment_theses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("research_evidence.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="SUPPORTING")  # SUPPORTING, CONTRADICTING, NEUTRAL
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    thesis: Mapped[InvestmentThesis] = relationship("InvestmentThesis", back_populates="evidence_links")
    evidence: Mapped[ResearchEvidenceModel] = relationship("ResearchEvidenceModel", lazy="selectin")

    __table_args__ = (
        Index("ix_thesis_evidence_lookup", "thesis_id", "evidence_id", unique=True),
        Index("ix_thesis_evidence_role", "thesis_id", "role"),
    )
