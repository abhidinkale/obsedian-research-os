from __future__ import annotations
import uuid
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.schemas.evidence import (
    ResearchEvidenceCreate,
    ResearchEvidenceResponse,
    EvidenceFilterParams,
    EvidenceType,
    EvidencePolarity,
    EvidenceBatchCreateRequest,
    EvidenceBatchCreateResponse,
)
from app.engines.research.evidence_service import evidence_service

router = APIRouter(prefix="/research/evidence", tags=["Research Evidence Layer"])


@router.post(
    "",
    response_model=ResearchEvidenceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Store Single Research Evidence",
    description="Stores an auditable research evidence item. Deduplicates deterministically via SHA-256 fingerprint.",
)
async def store_evidence(
    item: ResearchEvidenceCreate,
    db: AsyncSession = Depends(get_db),
) -> ResearchEvidenceResponse:
    record, was_created = await evidence_service.store_evidence(db=db, evidence=item)
    return evidence_service.to_response_schema(record)


@router.post(
    "/batch",
    response_model=EvidenceBatchCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Batch Ingest Research Evidence",
    description="Batch ingests multiple evidence items with deduplication statistics.",
)
async def store_evidence_batch(
    request: EvidenceBatchCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> EvidenceBatchCreateResponse:
    records, created_count, dedup_count = await evidence_service.store_evidence_batch(
        db=db, items=request.items
    )
    return EvidenceBatchCreateResponse(
        created_count=created_count,
        deduplicated_count=dedup_count,
        items=[evidence_service.to_response_schema(r) for r in records],
    )


@router.get(
    "/{evidence_id}",
    response_model=ResearchEvidenceResponse,
    summary="Retrieve Evidence by ID",
    description="Fetches a specific evidence record by its primary key UUID.",
)
async def get_evidence_by_id(
    evidence_id: str,
    db: AsyncSession = Depends(get_db),
) -> ResearchEvidenceResponse:
    try:
        uuid_val = uuid.UUID(evidence_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {evidence_id}")

    record = await evidence_service.get_evidence_by_id(db=db, evidence_id=uuid_val)
    if not record:
        raise HTTPException(status_code=404, detail=f"Research evidence '{evidence_id}' not found")

    return evidence_service.to_response_schema(record)


@router.get(
    "",
    response_model=List[ResearchEvidenceResponse],
    summary="Query & Filter Research Evidence",
    description="Queries research evidence corpus across symbol, type, polarity, source, provider, and temporal window.",
)
async def query_evidence(
    symbol: Optional[str] = Query(None, description="Filter by instrument symbol (e.g. BTC/USDT)"),
    entity_id: Optional[str] = Query(None, description="Filter by entity ID"),
    evidence_type: Optional[EvidenceType] = Query(None, description="Filter by taxonomy type"),
    polarity: Optional[EvidencePolarity] = Query(None, description="Filter by stance (SUPPORTING, CONTRADICTING, NEUTRAL)"),
    provider: Optional[str] = Query(None, description="Filter by provider (e.g. QUANT_ENGINE, BINANCE)"),
    source: Optional[str] = Query(None, description="Filter by origin source"),
    start_time: Optional[datetime] = Query(None, description="Filter by event_timestamp >= start_time (UTC)"),
    end_time: Optional[datetime] = Query(None, description="Filter by event_timestamp <= end_time (UTC)"),
    limit: int = Query(50, ge=1, le=500, description="Max records to return"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    db: AsyncSession = Depends(get_db),
) -> List[ResearchEvidenceResponse]:
    params = EvidenceFilterParams(
        symbol=symbol,
        entity_id=entity_id,
        evidence_type=evidence_type,
        polarity=polarity,
        provider=provider,
        source=source,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
        offset=offset,
    )
    records = await evidence_service.query_evidence(db=db, params=params)
    return [evidence_service.to_response_schema(r) for r in records]


@router.get(
    "/instrument/{symbol:path}",
    response_model=List[ResearchEvidenceResponse],
    summary="Retrieve Evidence for Instrument",
    description="Convenience endpoint returning chronologically ordered evidence for a specific instrument symbol.",
)
async def get_evidence_for_instrument(
    symbol: str,
    evidence_type: Optional[EvidenceType] = Query(None, description="Optional type filter"),
    polarity: Optional[EvidencePolarity] = Query(None, description="Optional polarity filter"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> List[ResearchEvidenceResponse]:
    params = EvidenceFilterParams(
        symbol=symbol,
        evidence_type=evidence_type,
        polarity=polarity,
        limit=limit,
        offset=offset,
    )
    records = await evidence_service.query_evidence(db=db, params=params)
    return [evidence_service.to_response_schema(r) for r in records]
