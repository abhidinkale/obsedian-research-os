from __future__ import annotations
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.core.database import get_db
from app.models.ledger import DecisionLedgerEntry
from app.schemas.surveillance import (
    SurveillanceCycleResult,
    SurveillanceStatusRead,
    StartSurveillanceRequest,
    DecisionLedgerRead,
)
from app.engines.surveillance.orchestrator import surveillance_orchestrator

router = APIRouter(prefix="/surveillance", tags=["Autonomous Surveillance & Orchestrator"])


@router.post(
    "/run",
    response_model=SurveillanceCycleResult,
    summary="Trigger Immediate Surveillance Cycle",
    description="Executes a complete on-demand surveillance cycle: market sync, quant & evidence, thesis falsification watchdog, debate triggers, and paper rebalances.",
)
async def run_surveillance_cycle(
    universe: Optional[List[str]] = Query(default=None, description="Optional universe symbols override"),
    db: AsyncSession = Depends(get_db),
) -> SurveillanceCycleResult:
    try:
        result = await surveillance_orchestrator.run_cycle(db=db, universe=universe)
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Surveillance cycle execution failed: {str(e)}",
        )


@router.get(
    "/status",
    response_model=SurveillanceStatusRead,
    summary="Get Surveillance Engine Status",
    description="Returns the running status, configured interval, cycle counts, latency, and recent alerts of the autonomous engine.",
)
async def get_surveillance_status() -> SurveillanceStatusRead:
    return surveillance_orchestrator.get_status()


@router.post(
    "/start",
    response_model=SurveillanceStatusRead,
    summary="Start Background Surveillance Worker",
    description="Starts the continuous 24/7 background surveillance loop.",
)
async def start_surveillance_worker(
    request: StartSurveillanceRequest,
) -> SurveillanceStatusRead:
    surveillance_orchestrator.start_loop(
        interval_seconds=request.interval_seconds,
        universe=request.universe,
    )
    return surveillance_orchestrator.get_status()


@router.post(
    "/stop",
    response_model=SurveillanceStatusRead,
    summary="Stop Background Surveillance Worker",
    description="Gracefully stops the continuous background surveillance worker.",
)
async def stop_surveillance_worker() -> SurveillanceStatusRead:
    surveillance_orchestrator.stop_loop()
    return surveillance_orchestrator.get_status()


@router.get(
    "/ledger",
    response_model=List[DecisionLedgerRead],
    summary="Query Immutable Decision Ledger",
    description="Retrieves auditable records of all autonomous falsifications, risk decisions, and paper trade rebalance events.",
)
async def get_decision_ledger(
    actor: Optional[str] = Query(default=None, description="Filter by actor (e.g. FALSIFICATION_WATCHDOG, SURVEILLANCE_ORCHESTRATOR)"),
    status: Optional[str] = Query(default=None, description="Filter by status (e.g. EXECUTED, REJECTED)"),
    symbol: Optional[str] = Query(default=None, description="Filter by asset symbol (e.g. BTC/USDT)"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> List[DecisionLedgerRead]:
    stmt = select(DecisionLedgerEntry)
    if actor:
        stmt = stmt.where(DecisionLedgerEntry.actor == actor)
    if status:
        stmt = stmt.where(DecisionLedgerEntry.status == status)
    if symbol:
        stmt = stmt.where(DecisionLedgerEntry.symbol == symbol)

    stmt = stmt.order_by(desc(DecisionLedgerEntry.created_at)).offset(offset).limit(limit)
    entries = list((await db.execute(stmt)).scalars().all())

    return [
        DecisionLedgerRead(
            id=e.id,
            action=e.action,
            actor=e.actor,
            market_type=e.market_type,
            symbol=e.symbol,
            status=e.status,
            reasoning=e.reasoning,
            metadata_payload=e.metadata_payload,
            created_at=e.created_at,
        )
        for e in entries
    ]
