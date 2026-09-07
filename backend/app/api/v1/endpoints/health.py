from __future__ import annotations
from datetime import datetime, timezone
from fastapi import APIRouter
from app.core.config import settings
from app.core.database import check_db_health
from app.schemas.health import HealthResponse

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="System Health & Connectivity Probe",
    description="Returns overall system status, environment details, and live PostgreSQL connectivity.",
)
async def health_check() -> HealthResponse:
    db_ok = await check_db_health()
    overall_status = "ok" if db_ok else "degraded"

    return HealthResponse(
        status=overall_status,
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        database_connected=db_ok,
        timestamp=datetime.now(timezone.utc),
        components={
            "api_server": "healthy",
            "database": "connected" if db_ok else "disconnected",
            "adapters_layer": "ready",
            "paper_trading": "simulation_mode",
        },
    )
