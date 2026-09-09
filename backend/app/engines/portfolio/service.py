from __future__ import annotations
import uuid
from decimal import Decimal
from typing import List, Optional, Dict
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload

from app.models.portfolio import PaperPortfolio, PaperPosition, PaperTrade
from app.schemas.portfolio import (
    PortfolioCreate,
    PortfolioRead,
    PositionRead,
    PaperTradeRead,
)
from app.schemas.market import MarketType, OrderSide


class PortfolioService:
    """Orchestrates paper portfolio accounts, position management, and metrics."""

    async def create_portfolio(
        self,
        db: AsyncSession,
        req: PortfolioCreate,
    ) -> PaperPortfolio:
        portfolio = PaperPortfolio(
            id=uuid.uuid4(),
            name=req.name,
            description=req.description,
            base_currency=req.base_currency,
            initial_cash=req.initial_cash,
            cash_balance=req.initial_cash,
            high_water_mark=req.initial_cash,
            is_active=True,
        )
        db.add(portfolio)
        await db.commit()
        await db.refresh(portfolio)
        return portfolio

    async def get_portfolio_by_id(
        self,
        db: AsyncSession,
        portfolio_id: uuid.UUID,
    ) -> Optional[PaperPortfolio]:
        stmt = (
            select(PaperPortfolio)
            .options(selectinload(PaperPortfolio.positions))
            .where(PaperPortfolio.id == portfolio_id)
        )
        return (await db.execute(stmt)).scalars().first()

    async def list_portfolios(
        self,
        db: AsyncSession,
    ) -> List[PaperPortfolio]:
        stmt = (
            select(PaperPortfolio)
            .options(selectinload(PaperPortfolio.positions))
            .order_by(desc(PaperPortfolio.created_at))
        )
        return list((await db.execute(stmt)).scalars().all())

    async def get_portfolio_trades(
        self,
        db: AsyncSession,
        portfolio_id: uuid.UUID,
    ) -> List[PaperTrade]:
        stmt = (
            select(PaperTrade)
            .where(PaperTrade.portfolio_id == portfolio_id)
            .order_by(desc(PaperTrade.executed_at))
        )
        return list((await db.execute(stmt)).scalars().all())

    def to_read_schema(
        self,
        p: PaperPortfolio,
        current_prices: Optional[Dict[str, Decimal]] = None,
    ) -> PortfolioRead:
        prices = current_prices or {}
        positions_read: List[PositionRead] = []
        total_market_val = Decimal("0.00")
        total_unrealized_pnl = Decimal("0.00")

        for pos in p.positions:
            price = prices.get(pos.symbol, pos.current_price)
            m_val = round(pos.quantity * price, 2)
            u_pnl = round((price - pos.average_entry_price) * pos.quantity, 2)
            total_market_val += m_val
            total_unrealized_pnl += u_pnl

            positions_read.append(
                PositionRead(
                    id=pos.id,
                    symbol=pos.symbol,
                    market_type=MarketType(pos.market_type),
                    quantity=pos.quantity,
                    average_entry_price=pos.average_entry_price,
                    current_price=price,
                    market_value=m_val,
                    unrealized_pnl=u_pnl,
                )
            )

        total_equity = p.cash_balance + total_market_val
        hwm = max(p.high_water_mark, total_equity)

        drawdown_pct = 0.0
        if hwm > Decimal("0.00"):
            drawdown_pct = round(float((hwm - total_equity) / hwm), 4)

        return PortfolioRead(
            id=p.id,
            name=p.name,
            description=p.description,
            base_currency=p.base_currency,
            initial_cash=p.initial_cash,
            cash_balance=p.cash_balance,
            high_water_mark=hwm,
            total_equity=total_equity,
            unrealized_pnl=total_unrealized_pnl,
            drawdown_pct=drawdown_pct,
            is_active=p.is_active,
            created_at=p.created_at,
            positions=positions_read,
        )


portfolio_service = PortfolioService()
