from __future__ import annotations
from datetime import datetime
from typing import Dict
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(..., description="Overall system health (e.g. 'ok', 'degraded')")
    app_name: str = Field(..., description="Application name")
    version: str = Field(..., description="Application version")
    environment: str = Field(..., description="Running environment")
    database_connected: bool = Field(..., description="PostgreSQL connectivity status")
    timestamp: datetime = Field(..., description="Server current UTC timestamp")
    components: Dict[str, str] = Field(default_factory=dict, description="Status of individual subcomponents")
