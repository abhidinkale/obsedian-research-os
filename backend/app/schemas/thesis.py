from __future__ import annotations
import uuid
from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.market import MarketType


class ThesisStatus(str, Enum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    INVALIDATED = "INVALIDATED"
    CLOSED = "CLOSED"


class ThesisDirection(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    NEUTRAL = "NEUTRAL"


class EvidenceRole(str, Enum):
    SUPPORTING = "SUPPORTING"
    CONTRADICTING = "CONTRADICTING"
    NEUTRAL = "NEUTRAL"


# ------------------------------------------------------------------------------
# Thesis Argument Schemas
# ------------------------------------------------------------------------------

class ThesisArgumentBase(BaseModel):
    agent_source: str = Field(default="QUANT_ENGINE", description="Origin agent or subsystem creating argument")
    stance: str = Field(..., description="BULL or BEAR")
    content: str = Field(..., description="Core argument narrative and reasoning")
    confidence_score: float = Field(default=0.5, ge=0.0, le=1.0, description="Confidence score [0.0, 1.0]")


class ThesisArgumentCreate(ThesisArgumentBase):
    pass


class ThesisArgumentRead(ThesisArgumentBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    thesis_id: Optional[uuid.UUID] = None
    created_at: Optional[datetime] = None


# ------------------------------------------------------------------------------
# Thesis Evidence Link Schemas
# ------------------------------------------------------------------------------

class ThesisEvidenceItemCreate(BaseModel):
    evidence_id: uuid.UUID = Field(..., description="Referenced ResearchEvidence UUID")
    role: EvidenceRole = Field(default=EvidenceRole.SUPPORTING, description="Role in thesis: SUPPORTING, CONTRADICTING, or NEUTRAL")
    weight: float = Field(default=1.0, ge=0.0, le=10.0, description="Relative significance weight")
    notes: Optional[str] = Field(default=None, description="Contextual note on why this evidence is linked")


class ThesisEvidenceItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    thesis_id: Optional[uuid.UUID] = None
    evidence_id: uuid.UUID
    role: EvidenceRole
    weight: float
    notes: Optional[str] = None
    created_at: Optional[datetime] = None
    
    # Enriched metadata for machine-readable provenance
    evidence_title: Optional[str] = None
    evidence_source: Optional[str] = None
    evidence_type: Optional[str] = None
    evidence_confidence: Optional[float] = None


# ------------------------------------------------------------------------------
# Investment Thesis Main Schemas
# ------------------------------------------------------------------------------

class InvestmentThesisBase(BaseModel):
    title: str = Field(..., max_length=200, description="Concise investment thesis headline")
    symbol: str = Field(..., max_length=50, description="Target instrument ticker/symbol")
    market_type: MarketType = Field(..., description="Market classification (INDIA, US, CRYPTO)")
    direction: ThesisDirection = Field(default=ThesisDirection.BULLISH, description="Thesis directional conviction")
    target_horizon_days: int = Field(default=90, ge=1, le=1825, description="Intended investment holding horizon in days")
    summary: str = Field(..., description="Comprehensive thesis summary synthesizing research")
    falsification_criteria: Optional[str] = Field(
        default=None, description="Explicit falsification criteria that would invalidate this thesis"
    )


class InvestmentThesisCreate(InvestmentThesisBase):
    arguments: List[ThesisArgumentCreate] = Field(default_factory=list, description="Structured arguments")
    evidence_links: List[ThesisEvidenceItemCreate] = Field(default_factory=list, description="Linked research evidence IDs")


class InvestmentThesisSynthesizeRequest(BaseModel):
    symbol: str = Field(..., description="Instrument symbol (e.g. BTC/USDT)")
    market_type: MarketType = Field(default=MarketType.CRYPTO, description="Market type")
    target_horizon_days: int = Field(default=90, ge=1, le=1825)
    title: Optional[str] = Field(default=None, description="Optional custom title")
    evidence_ids: Optional[List[uuid.UUID]] = Field(
        default=None, description="Explicit evidence IDs to synthesize from. If None, uses latest active evidence."
    )


class InvestmentThesisUpdateStatusRequest(BaseModel):
    status: ThesisStatus = Field(..., description="Target status: DRAFT, ACTIVE, INVALIDATED, or CLOSED")
    reason: Optional[str] = Field(default=None, description="Audit reason for state transition")
    triggering_evidence_id: Optional[uuid.UUID] = Field(default=None, description="Optional evidence ID triggering invalidation")


class InvestmentThesisRead(InvestmentThesisBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: ThesisStatus
    conviction_score: float = Field(default=0.5, ge=0.0, le=1.0, description="Computed conviction score [0.0, 1.0]")
    invalidation_reason: Optional[str] = None
    invalidated_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    arguments: List[ThesisArgumentRead] = Field(default_factory=list)
    evidence_links: List[ThesisEvidenceItemRead] = Field(default_factory=list)
    supporting_evidence_count: int = 0
    contradicting_evidence_count: int = 0
    neutral_evidence_count: int = 0
