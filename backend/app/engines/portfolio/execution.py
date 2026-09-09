from __future__ import annotations
import uuid
from decimal import Decimal
from datetime import datetime, timezone
from typing import List, Optional, Dict, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.portfolio import PaperPortfolio, PaperPosition, PaperTrade
from app.schemas.market import MarketType, OrderSide
from app.schemas.risk import PaperOrderPlan, TargetPortfolioPlan
from app.schemas.portfolio import PaperTradeRead, PortfolioRead, PositionRead
from app.engines.market_data.engine import MarketDataEngine


class PaperTradingExecutionEngine:
    """
    Simulates realistic paper trading execution against live market quotes:
    - Real-time quote retrieval
    - Slippage modeling
    - Fee modeling
    - Atomic cash & position accounting
    - Immutable trade fill ledger persistence
    """

    def __init__(
        self,
        market_data_engine: Optional[MarketDataEngine] = None,
        fee_rate: float = 0.001,  # 0.10% Binance spot taker fee
        slippage_bps: float = 0.0005,  # 5 bps slippage
    ):
        self.market_data_engine = market_data_engine or MarketDataEngine()
        self.fee_rate = Decimal(str(fee_rate))
        self.slippage_bps = Decimal(str(slippage_bps))

    async def execute_order_plan(
        self,
        db: AsyncSession,
        portfolio_id: uuid.UUID,
        orders: List[PaperOrderPlan],
        execution_prices: Optional[Dict[str, Decimal]] = None,
    ) -> List[PaperTradeRead]:
        """
        Executes a sequence of planned rebalancing orders atomically.
        """
        stmt = select(PaperPortfolio).where(PaperPortfolio.id == portfolio_id)
        portfolio = (await db.execute(stmt)).scalars().first()
        if not portfolio:
            raise ValueError(f"PaperPortfolio {portfolio_id} not found.")

        executed_trades: List[PaperTrade] = []
        positions_by_symbol: Dict[str, PaperPosition] = {p.symbol: p for p in portfolio.positions}

        for order in orders:
            sym = order.symbol
            m_type = order.market_type

            # Determine execution price
            exec_price: Decimal
            if execution_prices and sym in execution_prices:
                exec_price = execution_prices[sym]
            else:
                try:
                    quote = await self.market_data_engine.get_latest_quote(sym, m_type)
                    exec_price = quote.last_price
                except Exception:
                    exec_price = order.estimated_price

            if exec_price <= Decimal("0.00"):
                continue

            # Model slippage
            if order.side == OrderSide.BUY:
                effective_price = exec_price * (Decimal("1.0") + self.slippage_bps)
                slippage_cost = (effective_price - exec_price) * order.quantity
            else:
                effective_price = exec_price * (Decimal("1.0") - self.slippage_bps)
                slippage_cost = (exec_price - effective_price) * order.quantity

            effective_price = round(effective_price, 4)
            gross_val = round(order.quantity * effective_price, 2)
            fee = round(gross_val * self.fee_rate, 2)

            now_utc = datetime.now(timezone.utc)

            if order.side == OrderSide.BUY:
                total_cost = gross_val + fee
                # Cash check & dynamic scaling if cash insufficient
                if portfolio.cash_balance < total_cost:
                    available_gross = max(Decimal("0.00"), portfolio.cash_balance - fee)
                    if available_gross <= Decimal("0.00"):
                        continue
                    # Scale down quantity to fit cash
                    order.quantity = Decimal(str(round(float(available_gross / effective_price), 8)))
                    if order.quantity <= Decimal("0.00"):
                        continue
                    gross_val = round(order.quantity * effective_price, 2)
                    fee = round(gross_val * self.fee_rate, 2)
                    total_cost = gross_val + fee

                # Deduct cash
                portfolio.cash_balance -= total_cost

                # Update or create position
                if sym in positions_by_symbol:
                    pos = positions_by_symbol[sym]
                    old_val = pos.quantity * pos.average_entry_price
                    new_val = gross_val
                    total_qty = pos.quantity + order.quantity
                    pos.average_entry_price = round((old_val + new_val) / total_qty, 4)
                    pos.quantity = total_qty
                    pos.current_price = effective_price
                else:
                    new_pos = PaperPosition(
                        portfolio_id=portfolio.id,
                        symbol=sym,
                        market_type=m_type.value,
                        quantity=order.quantity,
                        average_entry_price=effective_price,
                        current_price=effective_price,
                    )
                    db.add(new_pos)
                    portfolio.positions.append(new_pos)
                    positions_by_symbol[sym] = new_pos

                trade = PaperTrade(
                    portfolio_id=portfolio.id,
                    thesis_id=order.thesis_id,
                    symbol=sym,
                    market_type=m_type.value,
                    side=OrderSide.BUY.value,
                    quantity=order.quantity,
                    price=effective_price,
                    fee=fee,
                    slippage=round(slippage_cost, 4),
                    total_cost=total_cost,
                    realized_pnl=None,
                    executed_at=now_utc,
                )
                db.add(trade)
                executed_trades.append(trade)

            elif order.side == OrderSide.SELL:
                if sym not in positions_by_symbol:
                    continue

                pos = positions_by_symbol[sym]
                sell_qty = min(pos.quantity, order.quantity)
                if sell_qty <= Decimal("0.00"):
                    continue

                sell_gross = round(sell_qty * effective_price, 2)
                sell_fee = round(sell_gross * self.fee_rate, 2)
                net_proceeds = sell_gross - sell_fee

                # Realized P&L = Proceeds - (Cost basis)
                cost_basis = round(sell_qty * pos.average_entry_price, 2)
                realized_pnl = net_proceeds - cost_basis

                # Add net proceeds to cash
                portfolio.cash_balance += net_proceeds

                # Update position
                if pos.quantity == sell_qty:
                    # Closed entirely
                    await db.delete(pos)
                    portfolio.positions.remove(pos)
                    del positions_by_symbol[sym]
                else:
                    pos.quantity -= sell_qty
                    pos.current_price = effective_price

                trade = PaperTrade(
                    portfolio_id=portfolio.id,
                    thesis_id=order.thesis_id,
                    symbol=sym,
                    market_type=m_type.value,
                    side=OrderSide.SELL.value,
                    quantity=sell_qty,
                    price=effective_price,
                    fee=sell_fee,
                    slippage=round(slippage_cost, 4),
                    total_cost=net_proceeds,
                    realized_pnl=realized_pnl,
                    executed_at=now_utc,
                )
                db.add(trade)
                executed_trades.append(trade)

        # Re-compute high water mark
        pos_val = sum(p.quantity * p.current_price for p in portfolio.positions)
        total_eq = portfolio.cash_balance + pos_val
        portfolio.high_water_mark = max(portfolio.high_water_mark, total_eq)

        await db.commit()
        for t in executed_trades:
            await db.refresh(t)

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
            for t in executed_trades
        ]


paper_trading_execution_engine = PaperTradingExecutionEngine()
