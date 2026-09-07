from __future__ import annotations
from datetime import datetime
from typing import List, Optional, Dict, Any, Tuple
from fastapi import APIRouter, Depends, Query, Path, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.schemas.market import MarketType
from app.schemas.market_data import (
    Instrument,
    CanonicalQuote,
    CanonicalBar,
    Timeframe,
    MarketSnapshot,
)
from app.engines.market_data.engine import market_data_engine

router = APIRouter(prefix="/market-data", tags=["Market Data Engine"])


@router.get(
    "/instruments",
    response_model=List[Instrument],
    summary="List Supported Instruments",
    description="Retrieves available instruments filtered by market type or ticker search keyword.",
)
async def list_instruments(
    market_type: Optional[MarketType] = Query(None, description="Filter by INDIA, US, or CRYPTO"),
    search: Optional[str] = Query(None, description="Search ticker symbol (e.g. AAPL, RELIANCE, BTC)"),
) -> List[Instrument]:
    universe: List[Tuple[str, MarketType]] = [
        ("RELIANCE.NS", MarketType.INDIA),
        ("TCS.NS", MarketType.INDIA),
        ("INFY.NS", MarketType.INDIA),
        ("AAPL", MarketType.US),
        ("MSFT", MarketType.US),
        ("NVDA", MarketType.US),
        ("SPY", MarketType.US),
        ("BTC/USDT", MarketType.CRYPTO),
        ("ETH/USDT", MarketType.CRYPTO),
        ("SOL/USDT", MarketType.CRYPTO),
    ]

    results: List[Instrument] = []
    for sym, mtype in universe:
        if market_type is not None and mtype != market_type:
            continue
        if search is not None and search.upper() not in sym.upper():
            continue
        inst = await market_data_engine.get_instrument(sym, mtype)
        results.append(inst)

    return results


@router.get(
    "/instruments/{symbol:path}",
    response_model=Instrument,
    summary="Get Instrument Metadata",
    description="Fetches canonical instrument metadata for a specific symbol.",
)
async def get_instrument_metadata(
    symbol: str = Path(..., description="Canonical ticker symbol"),
    market_type: Optional[MarketType] = Query(None, description="Optional market type hint"),
) -> Instrument:
    try:
        return await market_data_engine.get_instrument(symbol, market_type)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(
    "/quotes/{symbol:path}",
    response_model=CanonicalQuote,
    summary="Get Latest Quote",
    description="Returns the latest canonical quote for the symbol with full data provenance.",
)
async def get_latest_quote(
    symbol: str = Path(..., description="Ticker symbol (e.g. AAPL, RELIANCE.NS, BTC/USDT)"),
    market_type: Optional[MarketType] = Query(None, description="Optional market type hint"),
    db: AsyncSession = Depends(get_db),
) -> CanonicalQuote:
    try:
        return await market_data_engine.get_latest_quote(symbol, market_type, db=db)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(
    "/history/{symbol:path}",
    response_model=List[CanonicalBar],
    summary="Get Historical OHLCV Bars",
    description="Retrieves validated, deduplicated historical OHLCV bars sorted chronologically.",
)
async def get_historical_bars(
    symbol: str = Path(..., description="Ticker symbol (e.g. AAPL, RELIANCE.NS, BTC/USDT)"),
    market_type: Optional[MarketType] = Query(None, description="Optional market type hint"),
    timeframe: Timeframe = Query(Timeframe.D1, description="Bar timeframe: 1m, 5m, 15m, 1h, 4h, 1d, 1w"),
    start: Optional[datetime] = Query(None, description="Start timestamp in ISO 8601 UTC"),
    end: Optional[datetime] = Query(None, description="End timestamp in ISO 8601 UTC"),
    limit: int = Query(100, ge=1, le=1000, description="Max number of bars to return"),
    db: AsyncSession = Depends(get_db),
) -> List[CanonicalBar]:
    try:
        return await market_data_engine.get_historical_bars(
            symbol=symbol,
            market_type=market_type,
            timeframe=timeframe,
            start=start,
            end=end,
            limit=limit,
            db=db,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(
    "/status/{market_type}",
    response_model=Dict[str, Any],
    summary="Get Market Operational Status",
    description="Retrieves market session, operational state, and trading hours for a specific market.",
)
async def get_market_status(
    market_type: MarketType = Path(..., description="INDIA, US, or CRYPTO"),
) -> Dict[str, Any]:
    try:
        return await market_data_engine.get_market_status(market_type)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(
    "/snapshots/{symbol:path}",
    response_model=MarketSnapshot,
    summary="Get Market Snapshot",
    description="Combines instrument metadata, current session status, and real-time quote.",
)
async def get_market_snapshot(
    symbol: str = Path(..., description="Ticker symbol"),
    market_type: Optional[MarketType] = Query(None, description="Optional market type hint"),
    db: AsyncSession = Depends(get_db),
) -> MarketSnapshot:
    try:
        return await market_data_engine.get_snapshot(symbol, market_type, db=db)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
