from __future__ import annotations
import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.market import MarketType


class ThesisArgumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_source: str
    stance: str
    content: str
    confidence_score: float


class InvestmentThesisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    symbol: str
    market_type: MarketType
    direction: str
    status: str
    target_horizon_days: int
    summary: str
    falsification_criteria: Optional[str] = None
    created_at: datetime
    arguments: List[ThesisArgumentRead] = []
