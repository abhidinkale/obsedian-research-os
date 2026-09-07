from __future__ import annotations
import math
from decimal import Decimal
from datetime import datetime
from typing import List, Optional, Dict, Any
from app.schemas.backtest import (
    Trade,
    EquityPoint,
    PerformanceMetrics,
    BenchmarkMetrics,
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


def calculate_benchmark_metrics(
    strategy_equity_curve: List[EquityPoint],
    benchmark_bars: List[Any],  # List of CanonicalBar or items with timestamp and close
    benchmark_symbol: str = "BTC/USDT",
    annualization_factor: float = 365.0,
) -> Optional[BenchmarkMetrics]:
    """
    Computes benchmark-relative quantitative risk and return statistics:
    - Relative Return % (Strategy Return - Benchmark Return)
    - Beta (Sensitivity of strategy returns to benchmark returns)
    - Annualized Jensen's Alpha (Excess risk-adjusted return over benchmark)
    - Tracking Error % (Volatility of excess returns)
    - Information Ratio (Risk-adjusted excess return per unit of tracking error)
    """
    from app.schemas.backtest import BenchmarkMetrics

    if len(strategy_equity_curve) < 2 or len(benchmark_bars) < 2:
        return None

    # Index benchmark bars by timestamp
    bench_price_by_time: Dict[datetime, float] = {}
    for b in benchmark_bars:
        bench_price_by_time[b.timestamp] = float(b.close)

    # Match timestamps
    strat_returns: List[float] = []
    bench_returns: List[float] = []

    sorted_equity = sorted(strategy_equity_curve, key=lambda p: p.timestamp)
    matched_bench_prices: List[float] = []
    matched_strat_equities: List[float] = []

    for point in sorted_equity:
        if point.timestamp in bench_price_by_time:
            matched_strat_equities.append(float(point.total_equity))
            matched_bench_prices.append(bench_price_by_time[point.timestamp])

    if len(matched_bench_prices) < 2:
        return None

    for i in range(1, len(matched_strat_equities)):
        s_prev = matched_strat_equities[i - 1]
        s_curr = matched_strat_equities[i]
        b_prev = matched_bench_prices[i - 1]
        b_curr = matched_bench_prices[i]

        if s_prev > 0 and b_prev > 0:
            strat_returns.append((s_curr - s_prev) / s_prev)
            bench_returns.append((b_curr - b_prev) / b_prev)

    if len(strat_returns) < 2:
        return None

    # Total returns over matched window
    bench_start = matched_bench_prices[0]
    bench_end = matched_bench_prices[-1]
    bench_return_pct = ((bench_end - bench_start) / bench_start) * 100.0

    strat_start = matched_strat_equities[0]
    strat_end = matched_strat_equities[-1]
    strat_return_pct = ((strat_end - strat_start) / strat_start) * 100.0
    relative_return_pct = strat_return_pct - bench_return_pct

    n = len(strat_returns)
    mean_s = sum(strat_returns) / n
    mean_b = sum(bench_returns) / n

    cov_sb = sum((strat_returns[i] - mean_s) * (bench_returns[i] - mean_b) for i in range(n)) / (n - 1)
    var_b = sum((bench_returns[i] - mean_b) ** 2 for i in range(n)) / (n - 1)

    beta = (cov_sb / var_b) if var_b > 1e-12 else 1.0

    # Annualized Alpha (Jensen's alpha assuming risk_free = 0)
    ann_strat_return = mean_s * annualization_factor
    ann_bench_return = mean_b * annualization_factor
    alpha_annualized = ann_strat_return - (beta * ann_bench_return)

    # Tracking Error & Information Ratio
    excess_returns = [strat_returns[i] - bench_returns[i] for i in range(n)]
    mean_excess = sum(excess_returns) / n
    var_excess = sum((e - mean_excess) ** 2 for e in excess_returns) / (n - 1)
    std_excess = math.sqrt(var_excess) if var_excess > 0 else 0.0

    tracking_error_pct = std_excess * math.sqrt(annualization_factor) * 100.0
    information_ratio: Optional[Decimal] = None
    if std_excess > 1e-9:
        ir = (mean_excess * math.sqrt(annualization_factor)) / std_excess
        information_ratio = round(Decimal(str(ir)), 4)

    return BenchmarkMetrics(
        benchmark_symbol=benchmark_symbol,
        benchmark_return_pct=round(Decimal(str(bench_return_pct)), 2),
        relative_return_pct=round(Decimal(str(relative_return_pct)), 2),
        beta=round(Decimal(str(beta)), 4),
        alpha_annualized=round(Decimal(str(alpha_annualized * 100.0)), 2),
        tracking_error_pct=round(Decimal(str(tracking_error_pct)), 2),
        information_ratio=information_ratio,
    )
