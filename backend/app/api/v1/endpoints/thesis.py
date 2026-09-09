from __future__ import annotations
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.schemas.thesis import (
    InvestmentThesisCreate,
    InvestmentThesisRead,
    InvestmentThesisSynthesizeRequest,
    InvestmentThesisUpdateStatusRequest,
    ThesisStatus,
    ThesisDirection,
)
from app.engines.thesis.service import thesis_service

router = APIRouter(prefix="/theses", tags=["Investment Thesis Engine"])


@router.post(
    "",
    response_model=InvestmentThesisRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create Investment Thesis",
    description="Creates a structured investment thesis with explicit Bull/Bear arguments and validated research evidence links.",
)
async def create_thesis(
    request: InvestmentThesisCreate,
    db: AsyncSession = Depends(get_db),
) -> InvestmentThesisRead:
    try:
        thesis = await thesis_service.create_thesis(db=db, request=request)
        return thesis_service.to_read_schema(thesis)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create investment thesis: {str(e)}")


@router.post(
    "/synthesize",
    response_model=InvestmentThesisRead,
    status_code=status.HTTP_201_CREATED,
    summary="Synthesize Thesis from Research Evidence",
    description="Deterministically synthesizes an investment thesis from verified research evidence for an instrument.",
)
async def synthesize_thesis(
    request: InvestmentThesisSynthesizeRequest,
    db: AsyncSession = Depends(get_db),
) -> InvestmentThesisRead:
    try:
        thesis = await thesis_service.synthesize_thesis_from_evidence(db=db, request=request)
        return thesis_service.to_read_schema(thesis)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to synthesize thesis: {str(e)}")


@router.get(
    "",
    response_model=List[InvestmentThesisRead],
    summary="List Investment Theses",
    description="Lists and filters investment theses by symbol, status, and direction.",
)
async def list_theses(
    symbol: Optional[str] = Query(None, description="Filter by instrument symbol (e.g. BTC/USDT)"),
    status: Optional[ThesisStatus] = Query(None, description="Filter by status (DRAFT, ACTIVE, INVALIDATED, CLOSED)"),
    direction: Optional[ThesisDirection] = Query(None, description="Filter by direction (BULLISH, BEARISH, NEUTRAL)"),
    limit: int = Query(50, ge=1, le=200, description="Max results to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    db: AsyncSession = Depends(get_db),
) -> List[InvestmentThesisRead]:
    theses = await thesis_service.list_theses(
        db=db,
        symbol=symbol,
        status=status,
        direction=direction,
        limit=limit,
        offset=offset,
    )
    return [thesis_service.to_read_schema(t) for t in theses]


@router.get(
    "/{thesis_id}",
    response_model=InvestmentThesisRead,
    summary="Retrieve Investment Thesis by ID",
    description="Retrieves a complete investment thesis with nested arguments and linked research evidence.",
)
async def get_thesis(
    thesis_id: str,
    db: AsyncSession = Depends(get_db),
) -> InvestmentThesisRead:
    try:
        t_uuid = uuid.UUID(thesis_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {thesis_id}")

    thesis = await thesis_service.get_thesis_by_id(db=db, thesis_id=t_uuid)
    if not thesis:
        raise HTTPException(status_code=404, detail=f"Investment thesis '{thesis_id}' not found.")

    return thesis_service.to_read_schema(thesis)


@router.patch(
    "/{thesis_id}/status",
    response_model=InvestmentThesisRead,
    summary="Update Thesis Status Lifecycle",
    description="Transitions an investment thesis lifecycle state (e.g. to INVALIDATED or CLOSED) with an audit reason.",
)
async def update_thesis_status(
    thesis_id: str,
    request: InvestmentThesisUpdateStatusRequest,
    db: AsyncSession = Depends(get_db),
) -> InvestmentThesisRead:
    try:
        t_uuid = uuid.UUID(thesis_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {thesis_id}")

    try:
        updated = await thesis_service.update_thesis_status(
            db=db,
            thesis_id=t_uuid,
            new_status=request.status,
            reason=request.reason,
        )
        return thesis_service.to_read_schema(updated)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update thesis status: {str(e)}")
