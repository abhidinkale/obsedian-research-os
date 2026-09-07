from __future__ import annotations
import math
from decimal import Decimal
from typing import List, Optional
from app.schemas.backtest import (
    Trade,
    EquityPoint,
    PerformanceMetrics,
    OrderSide,
)


def calculate_performance_metrics(
    equity_curve: List[EquityPoint],
    trades: List[Trade],
    initial_capital: Decimal,
    total_fees_paid: Decimal,
    annualization_factor: float = 365.0,  # 365 for 24/7 crypto, 252 for equities
) -> PerformanceMetrics:
    """
    Computes standard quantitative and risk-adjusted metrics from the backtest equity curve and trade ledger.
    """
    if not equity_curve:
        return PerformanceMetrics(
            initial_capital=initial_capital,
            ending_capital=initial_capital,
            net_profit=Decimal("0"),
            total_return_pct=Decimal("0"),
            cagr_pct=Decimal("0"),
            max_drawdown_pct=Decimal("0"),
            sharpe_ratio=None,
            sortino_ratio=None,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate_pct=Decimal("0"),
            profit_factor=None,
            total_fees_paid=Decimal("0"),
        )

    ending_capital = equity_curve[-1].total_equity
    net_profit = ending_capital - initial_capital
    total_return_pct = (net_profit / initial_capital) * Decimal("100")

    # Max Drawdown
    max_drawdown_pct = max((point.drawdown_pct for point in equity_curve), default=Decimal("0"))

    # Trade statistics (based on sell/closed trades with realized P&L)
    closed_trades = [t for t in trades if t.side == OrderSide.SELL]
    winning_trades = sum(1 for t in closed_trades if t.realized_pnl > Decimal("0"))
    losing_trades = sum(1 for t in closed_trades if t.realized_pnl < Decimal("0"))
    total_closed = len(closed_trades)

    win_rate_pct = Decimal("0")
    if total_closed > 0:
        win_rate_pct = (Decimal(winning_trades) / Decimal(total_closed)) * Decimal("100")

    gross_profit = sum((t.realized_pnl for t in closed_trades if t.realized_pnl > Decimal("0")), Decimal("0"))
    gross_loss = abs(sum((t.realized_pnl for t in closed_trades if t.realized_pnl < Decimal("0")), Decimal("0")))

    profit_factor: Optional[Decimal] = None
    if gross_loss > Decimal("0"):
        profit_factor = round(gross_profit / gross_loss, 4)
    elif gross_profit > Decimal("0"):
        profit_factor = Decimal("999.0")  # Infinite / all winning

    # Returns series for Sharpe & Sortino
    returns: List[float] = []
    for i in range(1, len(equity_curve)):
        prev = float(equity_curve[i - 1].total_equity)
        curr = float(equity_curve[i].total_equity)
        if prev > 0:
            returns.append((curr - prev) / prev)

    sharpe_ratio: Optional[Decimal] = None
    sortino_ratio: Optional[Decimal] = None
    cagr_pct: Optional[Decimal] = None

    if len(returns) >= 2:
        mean_ret = sum(returns) / len(returns)
        variance = sum((r - mean_ret) ** 2 for r in returns) / (len(returns) - 1)
        std_ret = math.sqrt(variance) if variance > 0 else 0.0

        if std_ret > 0:
            annualized_sharpe = (mean_ret / std_ret) * math.sqrt(annualization_factor)
            sharpe_ratio = round(Decimal(str(annualized_sharpe)), 4)

        # Downside deviation for Sortino (returns < 0)
        downside_returns = [r for r in returns if r < 0]
        if downside_returns:
            downside_var = sum(r ** 2 for r in downside_returns) / len(returns)
            downside_std = math.sqrt(downside_var) if downside_var > 0 else 0.0
            if downside_std > 0:
                annualized_sortino = (mean_ret / downside_std) * math.sqrt(annualization_factor)
                sortino_ratio = round(Decimal(str(annualized_sortino)), 4)

        # CAGR
        days = len(equity_curve)
        years = days / annualization_factor
        if years > 0 and ending_capital > Decimal("0") and initial_capital > Decimal("0"):
            total_ratio = float(ending_capital / initial_capital)
            if total_ratio > 0:
                cagr = (total_ratio ** (1.0 / years)) - 1.0
                cagr_pct = round(Decimal(str(cagr * 100)), 2)

    return PerformanceMetrics(
        initial_capital=round(initial_capital, 2),
        ending_capital=round(ending_capital, 2),
        net_profit=round(net_profit, 2),
        total_return_pct=round(total_return_pct, 2),
        cagr_pct=cagr_pct,
        max_drawdown_pct=round(max_drawdown_pct, 2),
        sharpe_ratio=sharpe_ratio,
        sortino_ratio=sortino_ratio,
        total_trades=len(trades),
        winning_trades=winning_trades,
        losing_trades=losing_trades,
        win_rate_pct=round(win_rate_pct, 2),
        profit_factor=profit_factor,
        total_fees_paid=round(total_fees_paid, 2),
    )
