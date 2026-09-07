from __future__ import annotations
from typing import List
from fastapi import APIRouter
from app.adapters.registry import MarketAdapterRegistry
from app.schemas.market import MarketAdapterInfo

router = APIRouter()


@router.get(
    "/markets",
    response_model=List[MarketAdapterInfo],
    summary="Supported Market Adapters",
    description="Lists all registered market adapters, current session states, and trading hours specifications.",
)
async def list_markets() -> List[MarketAdapterInfo]:
    return MarketAdapterRegistry.get_all_market_info()
