from __future__ import annotations
from decimal import Decimal
from typing import Tuple, Optional
from datetime import datetime
from app.schemas.backtest import (
    Order,
    OrderSide,
    OrderType,
    OrderStatus,
    Trade,
    BacktestConfig,
)
from app.schemas.market_data import CanonicalBar
from app.engines.backtest.portfolio import SimulatedPortfolio


class ExecutionModel:
    """
    Deterministic execution simulation with configurable slippage and transaction fees.
    Ensures strict order matching without look-ahead bias.
    """
    def __init__(self, config: BacktestConfig):
        self.fee_bps = config.fee_bps
        self.slippage_bps = config.slippage_bps
        self.execution_mode = config.execution_mode

    def calculate_fill_price(self, side: OrderSide, base_price: Decimal) -> Tuple[Decimal, Decimal]:
        """
        Calculates execution price adjusted for slippage.
        BUY: slippage increases price.
        SELL: slippage decreases price.
        """
        slippage_rate = self.slippage_bps / Decimal("10000")
        if side == OrderSide.BUY:
            fill_price = base_price * (Decimal("1") + slippage_rate)
            slippage_amount = fill_price - base_price
        else:
            fill_price = base_price * (Decimal("1") - slippage_rate)
            slippage_amount = base_price - fill_price

        return fill_price, slippage_amount

    def calculate_fee(self, notional: Decimal) -> Decimal:
        """Calculates transaction fee from notional trade value."""
        fee_rate = self.fee_bps / Decimal("10000")
        return notional * fee_rate

    def try_fill_order(
        self,
        order: Order,
        bar: CanonicalBar,
        portfolio: SimulatedPortfolio,
        fill_at_open: bool = True,
    ) -> Optional[Trade]:
        """
        Attempts to fill an order against the given bar.
        fill_at_open=True fills at bar.open (standard next-bar open execution, strictly avoiding look-ahead).
        fill_at_open=False fills at bar.close.
        """
        if order.status != OrderStatus.PENDING:
            return None

        base_price = bar.open if fill_at_open else bar.close

        # Limit order logic
        if order.order_type == OrderType.LIMIT:
            if order.limit_price is None:
                order.status = OrderStatus.REJECTED
                order.rejection_reason = "Limit price required for LIMIT order"
                return None

            if order.side == OrderSide.BUY:
                if bar.low > order.limit_price:
                    return None  # Price never reached
                base_price = min(order.limit_price, base_price)
            elif order.side == OrderSide.SELL:
                if bar.high < order.limit_price:
                    return None  # Price never reached
                base_price = max(order.limit_price, base_price)

        fill_price, slippage = self.calculate_fill_price(order.side, base_price)
        notional = order.quantity * fill_price
        fee = self.calculate_fee(notional)

        # Pre-execution checks
        if order.side == OrderSide.BUY:
            required_cash = notional + fee
            if required_cash > portfolio.cash:
                order.status = OrderStatus.REJECTED
                order.rejection_reason = (
                    f"Insufficient cash: required {required_cash:,.2f}, available {portfolio.cash:,.2f}"
                )
                return None
        elif order.side == OrderSide.SELL:
            pos = portfolio.get_position(order.symbol)
            if order.quantity > pos.quantity:
                order.status = OrderStatus.REJECTED
                order.rejection_reason = (
                    f"Insufficient position: requested {order.quantity}, open {pos.quantity}"
                )
                return None

        # Execute fill in portfolio
        fill_time = bar.timestamp
        trade = portfolio.process_fill(
            order_id=order.order_id,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            fill_price=fill_price,
            fee=fee,
            slippage=slippage,
            timestamp=fill_time,
        )

        order.status = OrderStatus.FILLED
        order.filled_at = fill_time
        order.fill_price = fill_price
        order.fee = fee
        order.slippage = slippage

        return trade
