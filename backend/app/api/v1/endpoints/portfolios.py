from __future__ import annotations
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.portfolio import PortfolioCreate, PortfolioRead, PaperTradeRead
from app.schemas.risk import TargetPortfolioPlan
from app.engines.portfolio.service import portfolio_service
from app.engines.portfolio.construction import portfolio_construction_engine
from app.engines.portfolio.execution import paper_trading_execution_engine
from app.schemas.market import MarketType, OrderSide

router = APIRouter(prefix="/portfolios", tags=["Portfolio & Risk Engine"])


@router.post(
    "",
    response_model=PortfolioRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create Paper Portfolio",
    description="Creates a new paper trading portfolio account with initial cash balance.",
)
async def create_portfolio(
    request: PortfolioCreate,
    db: AsyncSession = Depends(get_db),
) -> PortfolioRead:
    p = await portfolio_service.create_portfolio(db, request)
    return portfolio_service.to_read_schema(p)


@router.get(
    "",
    response_model=List[PortfolioRead],
    summary="List Paper Portfolios",
    description="Lists all active paper trading portfolios.",
)
async def list_portfolios(
    db: AsyncSession = Depends(get_db),
) -> List[PortfolioRead]:
    portfolios = await portfolio_service.list_portfolios(db)
    return [portfolio_service.to_read_schema(p) for p in portfolios]


@router.get(
    "/{portfolio_id}",
    response_model=PortfolioRead,
    summary="Retrieve Paper Portfolio by ID",
    description="Retrieves a paper trading portfolio with current NAV, cash balance, and open positions.",
)
async def get_portfolio(
    portfolio_id: str,
    db: AsyncSession = Depends(get_db),
) -> PortfolioRead:
    try:
        p_uuid = uuid.UUID(portfolio_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {portfolio_id}")

    p = await portfolio_service.get_portfolio_by_id(db, p_uuid)
    if not p:
        raise HTTPException(status_code=404, detail=f"Portfolio {portfolio_id} not found.")
    return portfolio_service.to_read_schema(p)


@router.post(
    "/{portfolio_id}/plan",
    response_model=TargetPortfolioPlan,
    summary="Generate Target Portfolio & Rebalance Plan",
    description="Filters active CANDIDATE theses, applies Risk Engine constraints, and plans rebalancing orders.",
)
async def generate_plan(
    portfolio_id: str,
    db: AsyncSession = Depends(get_db),
) -> TargetPortfolioPlan:
    try:
        p_uuid = uuid.UUID(portfolio_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {portfolio_id}")

    try:
        plan = await portfolio_construction_engine.generate_target_plan(db, p_uuid)
        return plan
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate target plan: {str(e)}")


@router.post(
    "/{portfolio_id}/rebalance",
    response_model=List[PaperTradeRead],
    summary="Execute Portfolio Rebalance",
    description="Generates target allocation plan and executes paper trades against live market quotes.",
)
async def execute_rebalance(
    portfolio_id: str,
    db: AsyncSession = Depends(get_db),
) -> List[PaperTradeRead]:
    try:
        p_uuid = uuid.UUID(portfolio_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {portfolio_id}")

    try:
        plan = await portfolio_construction_engine.generate_target_plan(db, p_uuid)
        if not plan.rebalance_orders:
            return []
        trades = await paper_trading_execution_engine.execute_order_plan(
            db=db,
            portfolio_id=p_uuid,
            orders=plan.rebalance_orders,
        )
        return trades
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to execute rebalance: {str(e)}")


@router.get(
    "/{portfolio_id}/trades",
    response_model=List[PaperTradeRead],
    summary="List Executed Paper Trades",
    description="Retrieves the immutable audit ledger of executed paper trade fills for a portfolio.",
)
async def get_trades(
    portfolio_id: str,
    db: AsyncSession = Depends(get_db),
) -> List[PaperTradeRead]:
    try:
        p_uuid = uuid.UUID(portfolio_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid UUID format: {portfolio_id}")

    trades = await portfolio_service.get_portfolio_trades(db, p_uuid)
    return [
        PaperTradeRead(
            id=t.id,
            portfolio_id=t.portfolio_id,
            symbol=t.symbol,
            market_type=MarketType(t.market_type),
            side=OrderSide(t.side),
            quantity=t.quantity,
            price=t.price,
            fee=t.fee,
            slippage=t.slippage,
            total_cost=t.total_cost,
            realized_pnl=t.realized_pnl,
            thesis_id=t.thesis_id,
            executed_at=t.executed_at,
        )
        for t in trades
    ]
