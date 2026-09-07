from __future__ import annotations
import uuid
from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, ConfigDict
from app.schemas.market import MarketType


class DecisionLedgerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action: str
    actor: str
    market_type: Optional[MarketType] = None
    symbol: Optional[str] = None
    status: str
    reasoning: Optional[str] = None
    metadata_payload: Optional[Dict[str, Any]] = None
    created_at: datetime
