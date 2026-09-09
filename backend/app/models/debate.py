from __future__ import annotations
import uuid
from datetime import datetime
from typing import Any, Dict, List
from sqlalchemy import String, Float, ForeignKey, JSON, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin, UTCDateTime


class InvestmentDebate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Stores an immutable, auditable multi-agent investment debate record.
    Captures the decision timestamp, snapshot hash, independent Bull/Bear analyses,
    Judge synthesis, and model metadata.
    """
    __tablename__ = "investment_debates"

    thesis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investment_theses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    symbol: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    decision_timestamp: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, index=True)
    evidence_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    evidence_snapshot: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)

    bull_output: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    bear_output: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    judge_output: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)

    final_direction: Mapped[str] = mapped_column(String(20), nullable=False)
    conviction_score: Mapped[float] = mapped_column(Float, nullable=False)
    recommendation_state: Mapped[str] = mapped_column(String(20), nullable=False)

    model_provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(50), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(50), nullable=False, default="v1.0")
    token_cost_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    # Relationships
    thesis: Mapped["InvestmentThesis"] = relationship("InvestmentThesis")

    __table_args__ = (
        Index("ix_debates_thesis_created", "thesis_id", "created_at"),
        Index("ix_debates_symbol_decision", "symbol", "decision_timestamp"),
    )
