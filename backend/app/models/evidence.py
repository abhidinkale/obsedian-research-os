from __future__ import annotations
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Optional
from sqlalchemy import (
    String,
    Text,
    Float,
    Numeric,
    Integer,
    Boolean,
    Index,
    JSON,
    ForeignKey,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin, UTCDateTime


class ResearchEvidenceModel(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Stores canonical research evidence from quantitative engines, market feeds,
    filings, news, macro reports, and on-chain intelligence.
    Enforces auditable provenance, separate event vs ingestion timestamps,
    and deduplication fingerprints.
    """
    __tablename__ = "research_evidence"

    symbol: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    market_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # INDIA, US, CRYPTO
    entity_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    evidence_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    source_reference: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Event timestamp: when the event actually happened in reality
    event_timestamp: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, index=True)
    # Ingestion timestamp: when OBSEDIAN observed/computed this evidence
    ingestion_timestamp: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    
    provider: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    polarity: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # SUPPORTING, CONTRADICTING, NEUTRAL
    quantitative_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)
    quantitative_unit: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    evidence_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    
    # Versioning and superseding
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_superseded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    superseded_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("research_evidence.id", ondelete="SET NULL"),
        nullable=True,
    )

    __table_args__ = (
        Index("ix_evidence_symbol_timestamp", "symbol", "event_timestamp"),
        Index("ix_evidence_type_timestamp", "evidence_type", "event_timestamp"),
        Index("ix_evidence_symbol_type_timestamp", "symbol", "evidence_type", "event_timestamp"),
        Index("ix_evidence_polarity_timestamp", "polarity", "event_timestamp"),
        Index("ix_evidence_source_timestamp", "source", "event_timestamp"),
    )
