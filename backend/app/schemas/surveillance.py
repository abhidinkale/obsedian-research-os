from __future__ import annotations
import uuid
from decimal import Decimal
from datetime import datetime
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.market import MarketType


class AlertSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AlertCategory(str, Enum):
    MARKET_DATA = "MARKET_DATA"
    FALSIFICATION = "FALSIFICATION"
    DEBATE = "DEBATE"
    CIRCUIT_BREAKER = "CIRCUIT_BREAKER"
    REBALANCE = "REBALANCE"
    SYSTEM = "SYSTEM"


class SurveillanceAlert(BaseModel):
    """Structured surveillance alert emitted during background or on-demand cycles."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    severity: AlertSeverity
    category: AlertCategory
    symbol: Optional[str] = None
    message: str
    timestamp: datetime
    details: Dict[str, Any] = Field(default_factory=dict)


class SurveillanceCycleResult(BaseModel):
    """Detailed summary outcome of a single surveillance execution cycle."""
    model_config = ConfigDict(from_attributes=True)

    cycle_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    started_at: datetime
    completed_at: datetime
    duration_ms: float
    universe: List[str]
    bars_ingested: int = 0
    evidence_created: int = 0
    theses_evaluated: int = 0
    theses_invalidated: int = 0
    debates_run: int = 0
    trades_executed: int = 0
    alerts: List[SurveillanceAlert] = Field(default_factory=list)


class SurveillanceStatusRead(BaseModel):
    """Current operational state and health metrics of the surveillance orchestrator."""
    model_config = ConfigDict(from_attributes=True)

    is_running: bool
    interval_seconds: int
    total_cycles_completed: int
    last_cycle_timestamp: Optional[datetime] = None
    last_cycle_duration_ms: Optional[float] = None
    last_cycle_status: str = "IDLE"
    tracked_universe: List[str] = Field(default_factory=list)
    recent_alerts: List[SurveillanceAlert] = Field(default_factory=list)


class StartSurveillanceRequest(BaseModel):
    interval_seconds: int = Field(default=60, ge=5, le=86400, description="Loop sleep interval in seconds")
    universe: Optional[List[str]] = Field(default=None, description="Optional custom universe override")


class DecisionLedgerRead(BaseModel):
    """Audit entry model representing an immutable decision ledger record."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action: str
    actor: str
    market_type: Optional[str] = None
    symbol: Optional[str] = None
    status: str
    reasoning: Optional[str] = None
    metadata_payload: Optional[Dict[str, Any]] = None
    created_at: datetime
