from __future__ import annotations
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.schemas.backtest import (
    BacktestRunRequest,
    BacktestRunResponse,
    MultiAssetBacktestRunRequest,
    MultiAssetBacktestRunResponse,
    OutOfSampleRequest,
    OutOfSampleResponse,
    SensitivityAnalysisRequest,
    SensitivityAnalysisResponse,
    StrategyMetadata,
)
from app.engines.backtest.engine import backtest_engine
from app.engines.backtest.strategy import StrategyRegistry
from app.engines.market_data.engine import market_data_engine

router = APIRouter(prefix="/backtest", tags=["Backtesting Engine"])


@router.get(
    "/strategies",
    response_model=List[StrategyMetadata],
    summary="List Available Backtest Strategies",
    description="Returns registry of built-in deterministic quantitative strategies with parameter metadata.",
)
async def list_strategies() -> List[StrategyMetadata]:
    return StrategyRegistry.list_strategies()


@router.post(
    "/run",
    response_model=BacktestRunResponse,
    summary="Execute Single-Asset Backtest Simulation",
    description="Runs a deterministic historical backtest replay over real market data without look-ahead bias.",
)
async def run_backtest(
    request: BacktestRunRequest,
    db: AsyncSession = Depends(get_db),
) -> BacktestRunResponse:
    try:
        strategy = StrategyRegistry.get(request.strategy_name, **request.strategy_params)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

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
            benchmark_symbol=request.benchmark_symbol,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/run-multi-asset",
    response_model=MultiAssetBacktestRunResponse,
    summary="Execute Synchronized Multi-Asset Backtest Simulation",
    description="Runs a synchronized multi-asset replay across multiple instruments (e.g. BTC/USDT and ETH/USDT).",
)
async def run_multi_asset_backtest(
    request: MultiAssetBacktestRunRequest,
    db: AsyncSession = Depends(get_db),
) -> MultiAssetBacktestRunResponse:
    try:
        strategy = StrategyRegistry.get(request.strategy_name, **request.strategy_params)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    bars_by_symbol = {}
    try:
        for sym in request.symbols:
            bars = await market_data_engine.get_historical_bars(
                symbol=sym,
                market_type=request.market_type,
                timeframe=request.timeframe,
                start=request.start,
                end=request.end,
                limit=request.limit,
                db=db,
            )
            bars_by_symbol[sym] = bars

        response = backtest_engine.run_multi_asset_replay(
            bars_by_symbol=bars_by_symbol,
            strategy=strategy,
            config=request.config,
            benchmark_symbol=request.benchmark_symbol or request.symbols[0],
        )

        # Persist multi-asset run
        first_bars = next(iter(bars_by_symbol.values()), [])
        if first_bars:
            await backtest_engine.persist_run(
                db=db,
                response=response,
                symbols=request.symbols,
                start_date=first_bars[0].timestamp,
                end_date=first_bars[-1].timestamp,
                data_provenance={"provider": first_bars[0].provenance.provider, "source": first_bars[0].provenance.source},
            )

        return response
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/out-of-sample",
    response_model=OutOfSampleResponse,
    summary="Execute Out-of-Sample / Walk-Forward Backtest",
    description="Strictly partitions historical bars into in-sample and out-of-sample periods to evaluate overfitting.",
)
async def run_out_of_sample(
    request: OutOfSampleRequest,
    db: AsyncSession = Depends(get_db),
) -> OutOfSampleResponse:
    try:
        strategy = StrategyRegistry.get(request.strategy_name, **request.strategy_params)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    target_symbol = request.symbols[0]
    try:
        bars = await market_data_engine.get_historical_bars(
            symbol=target_symbol,
            market_type=request.market_type,
            timeframe=request.timeframe,
            limit=request.limit,
            db=db,
        )

        return backtest_engine.run_out_of_sample_test(
            bars=bars,
            strategy=strategy,
            config=request.config,
            in_sample_ratio=request.in_sample_ratio,
            benchmark_symbol=request.benchmark_symbol,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/sensitivity",
    response_model=SensitivityAnalysisResponse,
    summary="Execute Friction & Cost Sensitivity Analysis",
    description="Evaluates strategy performance across a matrix of fee and slippage levels.",
)
async def run_sensitivity(
    request: SensitivityAnalysisRequest,
    db: AsyncSession = Depends(get_db),
) -> SensitivityAnalysisResponse:
    try:
        strategy = StrategyRegistry.get(request.strategy_name, **request.strategy_params)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    try:
        bars = await market_data_engine.get_historical_bars(
            symbol=request.symbol,
            market_type=request.market_type,
            timeframe=request.timeframe,
            limit=request.limit,
            db=db,
        )

        return backtest_engine.run_sensitivity_analysis(
            bars=bars,
            strategy=strategy,
            fee_bps_grid=request.fee_bps_grid,
            slippage_bps_grid=request.slippage_bps_grid,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get(
    "/runs/{run_id}",
    response_model=Dict[str, Any],
    summary="Retrieve Persisted Backtest Run by ID",
    description="Retrieves a complete persisted backtest run and its granular trade ledger audit trail.",
)
async def get_persisted_backtest_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    run_data = await backtest_engine.get_persisted_run(db=db, run_id=run_id)
    if not run_data:
        raise HTTPException(status_code=404, detail=f"Backtest run '{run_id}' not found.")
    return run_data
