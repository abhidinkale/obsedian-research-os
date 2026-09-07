from __future__ import annotations
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.schemas.market import MarketType


class EvidenceType(str, Enum):
    QUANT_SIGNAL = "QUANT_SIGNAL"
    MARKET_DATA = "MARKET_DATA"
    NEWS = "NEWS"
    FILINGS = "FILINGS"
    FUNDAMENTAL = "FUNDAMENTAL"
    MACRO = "MACRO"
    CORPORATE_EVENT = "CORPORATE_EVENT"
    ON_CHAIN = "ON_CHAIN"
    ANALYST_RESEARCH = "ANALYST_RESEARCH"
    OTHER = "OTHER"


class EvidencePolarity(str, Enum):
    SUPPORTING = "SUPPORTING"
    CONTRADICTING = "CONTRADICTING"
    NEUTRAL = "NEUTRAL"


def compute_evidence_content_hash(
    symbol: Optional[str],
    evidence_type: str,
    source: str,
    event_timestamp: datetime,
    title: str,
    quantitative_value: Optional[Decimal | float] = None,
) -> str:
    """
    Computes a deterministic SHA-256 fingerprint of the core evidence event.
    Guarantees reproducible deduplication identity across ingestion channels.
    """
    # Normalize timestamp to UTC ISO-8601 string
    utc_ts = event_timestamp.astimezone(timezone.utc).isoformat() if event_timestamp.tzinfo else f"{event_timestamp.isoformat()}Z"
    sym = (symbol or "").strip().upper()
    val_str = f"{float(quantitative_value):.6f}" if quantitative_value is not None else "NONE"
    
    canonical_repr = f"{sym}|{evidence_type.upper()}|{source.strip().upper()}|{utc_ts}|{title.strip()}|{val_str}"
    return hashlib.sha256(canonical_repr.encode("utf-8")).hexdigest()


class ResearchEvidenceBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: Optional[str] = Field(default=None, description="Instrument ticker/symbol (e.g. BTC/USDT)")
    market_type: Optional[MarketType] = Field(default=None, description="Market classification (INDIA, US, CRYPTO)")
    entity_id: Optional[str] = Field(default=None, description="Broader entity identifier (e.g. company CIK, coin ID)")
    evidence_type: EvidenceType = Field(..., description="Classification in extensible evidence taxonomy")
    title: str = Field(..., max_length=255, description="Concise headline or signal summary")
    summary: str = Field(..., description="Detailed content, narrative, or diagnostic explanation")
    source: str = Field(..., max_length=100, description="Authoritative origin (e.g. OBSEDIAN_QUANT_ENGINE, SEC_EDGAR, BINANCE)")
    source_reference: Optional[str] = Field(default=None, max_length=255, description="Document ID, URI, or signal identifier")
    event_timestamp: datetime = Field(..., description="Strict UTC timestamp when the event occurred in the world")
    ingestion_timestamp: Optional[datetime] = Field(default=None, description="Strict UTC timestamp when OBSEDIAN ingested/computed it")
    provider: str = Field(..., max_length=100, description="Pipeline or provider name (e.g. BINANCE, QUANT_ENGINE)")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Confidence/reliability score [0.0, 1.0]")
    polarity: EvidencePolarity = Field(default=EvidencePolarity.NEUTRAL, description="Stance: SUPPORTING, CONTRADICTING, or NEUTRAL")
    quantitative_value: Optional[Decimal] = Field(default=None, description="Numerical metric if applicable (e.g. RSI value, P/E, EPS)")
    quantitative_unit: Optional[str] = Field(default=None, max_length=50, description="Unit of measurement (e.g. %, USD, ratio)")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Diagnostic parameters, inputs, or raw payload context")

    @field_validator("event_timestamp", "ingestion_timestamp", mode="before")
    @classmethod
    def enforce_utc_timestamp(cls, v: Any) -> Any:
        if v is None:
            return v
        if isinstance(v, str):
            v = datetime.fromisoformat(v.replace("Z", "+00:00"))
        if isinstance(v, datetime):
            if v.tzinfo is None:
                raise ValueError("Naive timestamps are strictly forbidden. Timestamp must be timezone-aware (UTC).")
            # Convert to UTC
            return v.astimezone(timezone.utc)
        return v


class ResearchEvidenceCreate(ResearchEvidenceBase):
    pass


class ResearchEvidenceResponse(ResearchEvidenceBase):
    id: str = Field(..., description="Unique UUID primary key")
    content_hash: str = Field(..., description="Deterministic SHA-256 deduplication fingerprint")
    version: int = Field(default=1, description="Version number of this evidence record")
    is_superseded: bool = Field(default=False, description="Whether this record has been superseded by a newer version")
    superseded_by_id: Optional[str] = Field(default=None, description="ID of superseding evidence record if applicable")
    created_at: datetime = Field(..., description="System creation timestamp in UTC")


class EvidenceFilterParams(BaseModel):
    symbol: Optional[str] = None
    entity_id: Optional[str] = None
    evidence_type: Optional[EvidenceType] = None
    polarity: Optional[EvidencePolarity] = None
    provider: Optional[str] = None
    source: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    include_superseded: bool = False
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def enforce_utc(cls, v: Any) -> Any:
        if v is None:
            return v
        if isinstance(v, str):
            v = datetime.fromisoformat(v.replace("Z", "+00:00"))
        if isinstance(v, datetime):
            if v.tzinfo is None:
                raise ValueError("Time filters must be timezone-aware UTC datetimes.")
            return v.astimezone(timezone.utc)
        return v


class EvidenceBatchCreateRequest(BaseModel):
    items: List[ResearchEvidenceCreate] = Field(min_length=1, max_length=500)


class EvidenceBatchCreateResponse(BaseModel):
    created_count: int
    deduplicated_count: int
    items: List[ResearchEvidenceResponse]


# ------------------------------------------------------------------------------
# Milestone 4.3 Investment Thesis Preparation Schemas
# ------------------------------------------------------------------------------

class ThesisEvidenceDraft(BaseModel):
    """
    Canonical structure for Milestone 4.3 to link structured research evidence
    categorized by polarity (supporting, contradicting, neutral) into an investment thesis.
    """
    model_config = ConfigDict(from_attributes=True)

    thesis_id: Optional[str] = None
    symbol: str
    market_type: MarketType
    title: str
    summary: str
    direction: str = Field(default="BULLISH", description="Thesis stance: BULLISH or BEARISH")
    target_horizon_days: int = 90
    supporting_evidence_ids: List[str] = Field(default_factory=list, description="IDs of evidence validating the thesis")
    contradicting_evidence_ids: List[str] = Field(default_factory=list, description="IDs of evidence challenging the thesis (Bear case)")
    neutral_evidence_ids: List[str] = Field(default_factory=list, description="IDs of contextual / baseline evidence")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
