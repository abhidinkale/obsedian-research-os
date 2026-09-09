from __future__ import annotations
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.schemas.debate import (
    StartDebateRequest,
    InvestmentDebateRead,
    BullCase,
    BearCase,
    JudgeSynthesis,
)
from app.engines.agents.debate.service import debate_service

router = APIRouter(prefix="/debates", tags=["Bull/Bear Investment Debate Engine"])


@router.post(
    "",
    response_model=InvestmentDebateRead,
    status_code=status.HTTP_201_CREATED,
    summary="Start Investment Debate",
    description="Triggers a multi-agent investment debate between independent Bull and Bear analysts, adjudicated by Judge.",
)
async def start_debate(
    request: StartDebateRequest,
    db: AsyncSession = Depends(get_db),
) -> InvestmentDebateRead:
    try:
        debate = await debate_service.start_debate(
            db=db,
            thesis_id=request.thesis_id,
            model_provider=request.model_provider,
            model_name=request.model_name,
        )
        return debate_service.to_read_schema(debate)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to conduct investment debate: {str(e)}")


@router.get(
    "/{debate_id}",
    response_model=InvestmentDebateRead,
    summary="Retrieve Debate Record by ID",
    description="Retrieves an immutable, auditable investment debate record by its UUID.",
)
async def get_debate(
    debate_id: str,
    db: AsyncSession = Depends(get_db),
) -> InvestmentDebateRead:
    try:
        d_uuid = uuid.UUID(debate_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {debate_id}")

    debate = await debate_service.get_debate_by_id(db=db, debate_id=d_uuid)
    if not debate:
        raise HTTPException(status_code=404, detail=f"Debate record '{debate_id}' not found.")

    return debate_service.to_read_schema(debate)


@router.get(
    "/thesis/{thesis_id}/latest",
    response_model=InvestmentDebateRead,
    summary="Retrieve Latest Debate for Thesis",
    description="Retrieves the most recent multi-agent debate conducted for a specific investment thesis.",
)
async def get_latest_debate_for_thesis(
    thesis_id: str,
    db: AsyncSession = Depends(get_db),
) -> InvestmentDebateRead:
    try:
        t_uuid = uuid.UUID(thesis_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {thesis_id}")

    debate = await debate_service.get_latest_debate_for_thesis(db=db, thesis_id=t_uuid)
    if not debate:
        raise HTTPException(status_code=404, detail=f"No debate found for thesis '{thesis_id}'.")

    return debate_service.to_read_schema(debate)


@router.get(
    "/{debate_id}/bull",
    response_model=BullCase,
    summary="Retrieve Bull Analyst Case",
    description="Retrieves exclusively the independent Bull Analyst case from an investment debate.",
)
async def get_bull_case(
    debate_id: str,
    db: AsyncSession = Depends(get_db),
) -> BullCase:
    try:
        d_uuid = uuid.UUID(debate_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {debate_id}")

    debate = await debate_service.get_debate_by_id(db=db, debate_id=d_uuid)
    if not debate:
        raise HTTPException(status_code=404, detail=f"Debate record '{debate_id}' not found.")

    return BullCase.model_validate(debate.bull_output)


@router.get(
    "/{debate_id}/bear",
    response_model=BearCase,
    summary="Retrieve Bear Analyst Case",
    description="Retrieves exclusively the independent Bear Analyst critique from an investment debate.",
)
async def get_bear_case(
    debate_id: str,
    db: AsyncSession = Depends(get_db),
) -> BearCase:
    try:
        d_uuid = uuid.UUID(debate_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {debate_id}")

    debate = await debate_service.get_debate_by_id(db=db, debate_id=d_uuid)
    if not debate:
        raise HTTPException(status_code=404, detail=f"Debate record '{debate_id}' not found.")

    return BearCase.model_validate(debate.bear_output)


@router.get(
    "/{debate_id}/judge",
    response_model=JudgeSynthesis,
    summary="Retrieve Judge Synthesis",
    description="Retrieves exclusively the judicial synthesis and recommendation from an investment debate.",
)
async def get_judge_synthesis(
    debate_id: str,
    db: AsyncSession = Depends(get_db),
) -> JudgeSynthesis:
    try:
        d_uuid = uuid.UUID(debate_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {debate_id}")

    debate = await debate_service.get_debate_by_id(db=db, debate_id=d_uuid)
    if not debate:
        raise HTTPException(status_code=404, detail=f"Debate record '{debate_id}' not found.")

    return JudgeSynthesis.model_validate(debate.judge_output)
