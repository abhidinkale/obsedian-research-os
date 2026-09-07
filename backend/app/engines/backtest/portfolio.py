from __future__ import annotations
import uuid
from decimal import Decimal
from datetime import datetime
from typing import Dict, List, Optional
from app.schemas.backtest import (
    Trade,
    PositionSnapshot,
    EquityPoint,
    OrderSide,
)


class Position:
    """
    Internal tracker for a single instrument's position.
    Supports long positions with exact cost basis accounting.
    """
    def __init__(self, symbol: str):
        self.symbol = symbol
        self.quantity = Decimal("0")
        self.avg_cost = Decimal("0")
        self.current_price = Decimal("0")
        self.realized_pnl = Decimal("0")

    @property
    def market_value(self) -> Decimal:
        return self.quantity * self.current_price

    @property
    def unrealized_pnl(self) -> Decimal:
        if self.quantity == Decimal("0"):
            return Decimal("0")
        return (self.current_price - self.avg_cost) * self.quantity

    def to_snapshot(self) -> PositionSnapshot:
        return PositionSnapshot(
            symbol=self.symbol,
            quantity=self.quantity,
            avg_cost=self.avg_cost,
            current_price=self.current_price,
            market_value=self.market_value,
            unrealized_pnl=self.unrealized_pnl,
            realized_pnl=self.realized_pnl,
        )


class SimulatedPortfolio:
    """
    Deterministic simulated portfolio accounting for cash, positions,
    transaction fees, slippage, and mark-to-market equity.
    """
    def __init__(self, initial_capital: Decimal = Decimal("100000.00")):
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.positions: Dict[str, Position] = {}
        self.trades: List[Trade] = []
        self.equity_curve: List[EquityPoint] = []
        self.peak_equity = initial_capital
        self.total_fees_paid = Decimal("0")

    def get_position(self, symbol: str) -> Position:
        clean = symbol.strip().upper()
        if clean not in self.positions:
            self.positions[clean] = Position(clean)
        return self.positions[clean]

    def process_fill(
        self,
        order_id: str,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        fill_price: Decimal,
        fee: Decimal,
        slippage: Decimal,
        timestamp: datetime,
    ) -> Trade:
        """
        Executes a trade fill, updating cash, position cost basis, and realized P&L.
        """
        clean = symbol.strip().upper()
        position = self.get_position(clean)
        position.current_price = fill_price

        realized_pnl = Decimal("0")

        if side == OrderSide.BUY:
            notional = quantity * fill_price
            total_cash_required = notional + fee
            if total_cash_required > self.cash:
                raise ValueError(
                    f"Insufficient cash for fill: required {total_cash_required}, available {self.cash}"
                )

            # Update cash
            self.cash -= total_cash_required
            self.total_fees_paid += fee

            # Update position average cost basis
            old_notional = position.quantity * position.avg_cost
            new_qty = position.quantity + quantity
            position.avg_cost = (old_notional + notional) / new_qty
            position.quantity = new_qty

        elif side == OrderSide.SELL:
            if quantity > position.quantity:
                raise ValueError(
                    f"Insufficient position to sell: requested {quantity}, open position {position.quantity}"
                )

            gross_proceeds = quantity * fill_price
            net_proceeds = gross_proceeds - fee
            self.cash += net_proceeds
            self.total_fees_paid += fee

            # Realized P&L on the sold quantity minus fees
            cost_basis_sold = quantity * position.avg_cost
            realized_pnl = gross_proceeds - cost_basis_sold - fee
            position.realized_pnl += realized_pnl

            # Update remaining quantity
            position.quantity -= quantity
            if position.quantity == Decimal("0"):
                position.avg_cost = Decimal("0")

        trade = Trade(
            trade_id=f"TRD-{uuid.uuid4().hex[:8].upper()}",
            order_id=order_id,
            symbol=clean,
            side=side,
            quantity=quantity,
            price=fill_price,
            fee=fee,
            slippage=slippage,
            timestamp=timestamp,
            realized_pnl=realized_pnl,
        )
        self.trades.append(trade)
        return trade

    def mark_to_market(self, timestamp: datetime, prices: Dict[str, Decimal]) -> EquityPoint:
        """
        Updates current prices for open positions, computes total portfolio equity,
        peak equity, and drawdown percentage.
        """
        holdings_value = Decimal("0")
        for sym, price in prices.items():
            clean = sym.strip().upper()
            if clean in self.positions:
                pos = self.positions[clean]
                pos.current_price = price
                holdings_value += pos.market_value

        total_equity = self.cash + holdings_value
        if total_equity > self.peak_equity:
            self.peak_equity = total_equity

        drawdown_pct = Decimal("0")
        if self.peak_equity > Decimal("0"):
            drawdown_pct = ((self.peak_equity - total_equity) / self.peak_equity) * Decimal("100")

        point = EquityPoint(
            timestamp=timestamp,
            cash=self.cash,
            holdings_value=holdings_value,
            total_equity=total_equity,
            drawdown_pct=drawdown_pct,
            peak_equity=self.peak_equity,
        )
        self.equity_curve.append(point)
        return point
