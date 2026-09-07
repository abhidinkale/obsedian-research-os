from __future__ import annotations
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.schemas.backtest import (
    BacktestRunRequest,
    BacktestRunResponse,
)
from app.engines.backtest.engine import backtest_engine
from app.engines.backtest.strategy import SMACrossoverStrategy, BuyAndHoldStrategy

router = APIRouter(prefix="/backtest", tags=["Backtesting Engine"])


@router.get(
    "/strategies",
    response_model=List[Dict[str, Any]],
    summary="List Available Backtest Strategies",
    description="Returns registry of built-in deterministic quantitative strategies.",
)
async def list_strategies() -> List[Dict[str, Any]]:
    return [
        {
            "name": "sma_crossover",
            "description": "Moving average trend-following crossover strategy (Fast SMA vs Slow SMA).",
            "default_params": {
                "fast_period": 5,
                "slow_period": 20,
                "allocation_pct": 0.95,
            },
        },
        {
            "name": "buy_and_hold",
            "description": "Passive buy-and-hold benchmark strategy.",
            "default_params": {
                "allocation_pct": 0.95,
            },
        },
    ]


@router.post(
    "/run",
    response_model=BacktestRunResponse,
    summary="Execute Backtest Simulation",
    description="Runs a deterministic historical backtest replay over real market data without look-ahead bias.",
)
async def run_backtest(
    request: BacktestRunRequest,
    db: AsyncSession = Depends(get_db),
) -> BacktestRunResponse:
    strategy_name = request.strategy_name.lower().strip()

    if strategy_name == "sma_crossover":
        fast = int(request.strategy_params.get("fast_period", 5))
        slow = int(request.strategy_params.get("slow_period", 20))
        alloc = request.strategy_params.get("allocation_pct", 0.95)
        strategy = SMACrossoverStrategy(fast_period=fast, slow_period=slow, allocation_pct=alloc)
    elif strategy_name in ("buy_and_hold", "benchmark"):
        alloc = request.strategy_params.get("allocation_pct", 0.95)
        strategy = BuyAndHoldStrategy(allocation_pct=alloc)
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown strategy '{request.strategy_name}'. Supported: 'sma_crossover', 'buy_and_hold'",
        )

    try:
        return await backtest_engine.run_from_market_data(
            symbol=request.symbol,
            market_type=request.market_type,
            timeframe=request.timeframe,
            start=request.start,
            end=request.end,
            limit=request.limit,
            strategy=strategy,
            config=request.config,
            db=db,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
