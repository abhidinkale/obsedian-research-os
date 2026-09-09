from __future__ import annotations
import hashlib
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.market import MarketType
from app.schemas.evidence import ResearchEvidenceResponse
from app.schemas.thesis import InvestmentThesisRead, ThesisDirection


class RecommendationState(str, Enum):
    NO_ACTION = "NO_ACTION"
    WATCH = "WATCH"
    CANDIDATE = "CANDIDATE"


def compute_evidence_snapshot_hash(evidence_list: List[ResearchEvidenceResponse]) -> str:
    """Computes a deterministic SHA-256 fingerprint over an evidence snapshot."""
    sorted_ev = sorted(evidence_list, key=lambda x: str(x.id))
    components = [f"{e.id}:{e.content_hash}:{e.event_timestamp.isoformat()}" for e in sorted_ev]
    raw = "|".join(components)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------
# Debate Context (Input Snapshot)
# ------------------------------------------------------------------------------

class DebateContext(BaseModel):
    """
    Immutable snapshot provided identically to both Bull and Bear agents at decision timestamp T.
    Guarantees strict isolation and eliminates look-ahead leakage.
    """
    model_config = ConfigDict(from_attributes=True)

    thesis_id: uuid.UUID
    symbol: str
    market_type: MarketType
    decision_timestamp: datetime
    investment_horizon_days: int
    evidence_snapshot: List[ResearchEvidenceResponse]
    evidence_snapshot_hash: str
    current_quant_signals: Dict[str, Any] = Field(default_factory=dict)
    current_thesis: InvestmentThesisRead
    market_context: Dict[str, Any] = Field(default_factory=dict)
    model_metadata: Dict[str, Any] = Field(default_factory=dict)


# ------------------------------------------------------------------------------
# Agent Outputs
# ------------------------------------------------------------------------------

class BullCase(BaseModel):
    """Structured thesis defense produced independently by the Bull Analyst."""
    model_config = ConfigDict(from_attributes=True)

    core_argument: str = Field(..., description="Central thesis defending long/upside hypothesis")
    supporting_evidence_ids: List[uuid.UUID] = Field(default_factory=list, description="IDs of cited evidence items")
    catalysts: List[str] = Field(default_factory=list, description="Forward upside catalysts")
    expected_path: str = Field(..., description="Expected price and valuation progression")
    risks_to_bull_case: List[str] = Field(default_factory=list, description="Key failure modes recognized by Bull")
    assumptions: List[str] = Field(default_factory=list, description="Explicit modeling assumptions")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Bull conviction score [0.0, 1.0]")
    falsification_conditions: List[str] = Field(default_factory=list, description="Concrete invalidation events")
    distinctions: Dict[str, List[str]] = Field(
        default_factory=lambda: {
            "evidence": [],
            "inference": [],
            "assumption": [],
            "uncertainty": [],
        },
        description="Epistemic categorization of arguments",
    )


class BearCase(BaseModel):
    """Structured thesis critique produced independently by the Bear Analyst."""
    model_config = ConfigDict(from_attributes=True)

    core_argument: str = Field(..., description="Central counter-thesis and critique of upside case")
    contradicting_evidence_ids: List[uuid.UUID] = Field(default_factory=list, description="IDs of cited counter-evidence")
    downside_catalysts: List[str] = Field(default_factory=list, description="Events triggering downside repricing")
    expected_failure_path: str = Field(..., description="Detailed failure progression and breakdown dynamics")
    risks_to_bear_case: List[str] = Field(default_factory=list, description="Conditions under which Bear case fails")
    assumptions: List[str] = Field(default_factory=list, description="Explicit skeptical assumptions")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Bear conviction score [0.0, 1.0]")
    falsification_conditions: List[str] = Field(default_factory=list, description="Concrete invalidation events")
    distinctions: Dict[str, List[str]] = Field(
        default_factory=lambda: {
            "evidence": [],
            "inference": [],
            "assumption": [],
            "uncertainty": [],
        },
        description="Epistemic categorization of arguments",
    )


class JudgeSynthesis(BaseModel):
    """Impartial multi-agent synthesis produced exclusively by the Judge."""
    model_config = ConfigDict(from_attributes=True)

    final_direction: ThesisDirection
    conviction_score: float = Field(..., ge=0.0, le=1.0, description="Net conviction score [0.0, 1.0]")
    strongest_bull_argument: str
    strongest_bear_argument: str
    key_agreements: List[str] = Field(default_factory=list)
    key_disagreements: List[str] = Field(default_factory=list)
    unresolved_questions: List[str] = Field(default_factory=list)
    decisive_evidence_ids: List[uuid.UUID] = Field(default_factory=list)
    key_risks: List[str] = Field(default_factory=list)
    catalysts: List[str] = Field(default_factory=list)
    invalidation_conditions: List[str] = Field(default_factory=list)
    recommendation_state: RecommendationState
    synthesis_rationale: str
    evidence_sufficiency_assessment: str


# ------------------------------------------------------------------------------
# Persistent Debate Record & Request Schemas
# ------------------------------------------------------------------------------

class StartDebateRequest(BaseModel):
    thesis_id: uuid.UUID = Field(..., description="Investment Thesis UUID to debate")
    model_provider: Optional[str] = Field(default=None, description="Optional LLM provider override (e.g. MOCK, OPENAI)")
    model_name: Optional[str] = Field(default=None, description="Optional LLM model override")


class InvestmentDebateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    thesis_id: uuid.UUID
    symbol: str
    decision_timestamp: datetime
    evidence_snapshot_hash: str
    evidence_snapshot: List[Dict[str, Any]] = Field(default_factory=list)
    bull_output: BullCase
    bear_output: BearCase
    judge_output: JudgeSynthesis
    final_direction: ThesisDirection
    conviction_score: float
    recommendation_state: RecommendationState
    model_provider: str
    model_name: str
    prompt_version: str
    token_cost_metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
