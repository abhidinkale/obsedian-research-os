from __future__ import annotations
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.schemas.quant import (
    SignalBatch,
    FactorMetadata,
    SignalComputeRequest,
)
from app.engines.quant.engine import quant_engine
from app.engines.market_data.engine import market_data_engine

router = APIRouter(prefix="/quant", tags=["Quant Signal Engine"])


@router.get(
    "/factors",
    response_model=List[FactorMetadata],
    summary="List Registered Quantitative Factors",
    description="Returns metadata, categories, and default parameters for all explainable quantitative factors.",
)
async def list_factors() -> List[FactorMetadata]:
    return quant_engine.list_factors()


@router.post(
    "/signals",
    response_model=SignalBatch,
    summary="Compute Quantitative Signals",
    description="Computes an ensemble of technical and statistical factors on historical market data with composite scoring.",
)
async def compute_signals(
    request: SignalComputeRequest,
    db: AsyncSession = Depends(get_db),
) -> SignalBatch:
    try:
        bars = await market_data_engine.get_historical_bars(
            symbol=request.symbol,
            market_type=request.market_type,
            timeframe=request.timeframe,
            limit=request.limit,
            db=db,
        )
        if not bars:
            raise HTTPException(
                status_code=404,
                detail=f"No historical market bars found for symbol {request.symbol}",
            )

        return quant_engine.compute_signals(
            symbol=request.symbol,
            bars=bars,
            factors=request.factors,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
