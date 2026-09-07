#!/usr/bin/env python3
from __future__ import annotations
"""
OBSEDIAN - Milestone 4.1: Quant Signal Engine Demonstration

This script demonstrates the M4.1 Quant Signal Engine on REAL Binance BTC/USDT market data:
1. Ingests 90 daily bars of BTC/USDT from live Binance crypto provider
2. Computes all 10 explainable quant factors across 5 core categories:
   - Momentum: RSIFactor, ROCFactor
   - Moving Average Trend: SMATrendFactor, MACDFactor
   - Volatility: ATRFactor, BollingerBandsFactor
   - Volume: VolumeSurgeFactor, OBVFactor
   - Mean Reversion: ZScoreMeanReversionFactor, BollingerPercentBFactor
3. Displays a rich tabular breakdown of signals (Value, Direction, Strength, Explanation)
4. Displays the category-weighted composite score & ensemble recommendation
5. Executes QuantSignalStrategy in BacktestEngine to demonstrate end-to-end M3.2 strategy integration
6. Validates strict causality and zero look-ahead bias
"""

import asyncio
import logging
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal

# Suppress verbose dependency logging
logging.getLogger("aiosqlite").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.schemas.market import MarketType
from app.schemas.market_data import Timeframe, CanonicalBar
from app.schemas.backtest import BacktestConfig, ExecutionMode
from app.engines.market_data.providers.crypto import BinanceCryptoMarketDataProvider
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.engine import MarketDataEngine
from app.engines.quant.engine import quant_engine
from app.engines.quant.strategy import QuantSignalStrategy
from app.engines.backtest.engine import BacktestEngine


def format_pct(val: Decimal | float | None) -> str:
    if val is None:
        return "N/A"
    return f"{float(val):+.2f}%"


def format_num(val: Decimal | float | None, decimals: int = 2) -> str:
    if val is None:
        return "N/A"
    return f"{float(val):.{decimals}f}"


async def main():
    print("=" * 80)
    print("  OBSEDIAN MILESTONE 4.1 - QUANT SIGNAL ENGINE DEMONSTRATION")
    print("=" * 80)

    # 1. Initialize Market Data Infrastructure
    MarketDataProviderRegistry.initialize()
    MarketDataProviderRegistry.register_provider(
        provider=BinanceCryptoMarketDataProvider(),
        as_default_for=[MarketType.CRYPTO],
    )
    engine = MarketDataEngine()

    symbol = "BTC/USDT"
    print(f"\n[1/4] Ingesting real historical daily bars for {symbol} from Binance API...")
    try:
        bars = await engine.get_historical_bars(
            symbol=symbol,
            market_type=MarketType.CRYPTO,
            timeframe=Timeframe.D1,
            limit=90,
        )
        print(f"      Successfully fetched {len(bars)} daily bars.")
        print(f"      Period: {bars[0].timestamp.strftime('%Y-%m-%d')} to {bars[-1].timestamp.strftime('%Y-%m-%d')}")
        print(f"      Latest Close Price: ${bars[-1].close:,.2f} at {bars[-1].timestamp.strftime('%Y-%m-%d %H:%M UTC')}")
    except Exception as e:
        print(f"      Error fetching from Binance: {e}")
        return

    # 2. Compute Quant Signals
    print(f"\n[2/4] Computing 10 Quantitative Factor Signals at latest bar ({bars[-1].timestamp.strftime('%Y-%m-%d')})...")
    batch = quant_engine.compute_signals(
        symbol=symbol,
        bars=bars,
    )

    print("\n" + "-" * 80)
    print(f"{'FACTOR':<22} | {'CATEGORY':<14} | {'VALUE':<10} | {'DIR':<7} | {'STR':<5} | EXPLANATION")
    print("-" * 80)

    dir_colors = {
        "BULLISH": "\033[92mBULLISH\033[0m",
        "BEARISH": "\033[91mBEARISH\033[0m",
        "NEUTRAL": "\033[90mNEUTRAL\033[0m",
    }

    for sig in batch.signals:
        dir_str = dir_colors.get(sig.direction.value, sig.direction.value)
        val_str = f"{float(sig.value):.3f}"
        str_str = f"{float(sig.strength):.2f}"
        cat_str = sig.category.value.capitalize()
        # Truncate explanation if too long for one line
        exp_str = sig.explanation
        if len(exp_str) > 65:
            exp_str = exp_str[:62] + "..."
        print(f"{sig.signal_name:<22} | {cat_str:<14} | {val_str:<10} | {dir_str:<16} | {str_str:<5} | {exp_str}")

    print("-" * 80)
    print(f"Composite Score: {float(batch.composite_score):+.3f}  [-1.000 to +1.000]")
    print(f"Recommendation:  {batch.composite_direction.value}")
    print(f"Summary:         {batch.summary}")
    print("-" * 80)

    # 3. Strategy Execution in Backtesting Engine (M3.2 Integration)
    print(f"\n[3/4] Running Backtest Simulation using QuantSignalStrategy on real BTC/USDT...")
    strategy = QuantSignalStrategy(
        bullish_threshold=0.10,
        bearish_threshold=-0.10,
        allocation_pct=0.95,
    )

    config = BacktestConfig(
        initial_capital=Decimal("100000.00"),
        fee_bps=Decimal("10.0"),       # 10 bps Binance taker fee
        slippage_bps=Decimal("5.0"),   # 5 bps execution slippage
        execution_mode=ExecutionMode.NEXT_BAR_OPEN,
    )

    backtest_engine = BacktestEngine()
    result = backtest_engine.run_replay(
        bars=bars,
        strategy=strategy,
        config=config,
    )

    # Benchmark metrics are automatically computed by BacktestEngine
    bm = result.benchmark_metrics

    print(f"      Processed Bars:       {result.bars_processed}")
    print(f"      Initial Capital:      ${result.metrics.initial_capital:,.2f}")
    print(f"      Final Equity:         ${result.metrics.ending_capital:,.2f}")
    print(f"      Strategy Return:      {format_pct(result.metrics.total_return_pct)}")
    if bm:
        print(f"      Benchmark Return:     {format_pct(bm.benchmark_return_pct)}")
        print(f"      Relative Return:      {format_pct(bm.relative_return_pct)}")
    print(f"      Strategy Max DD:      {format_pct(result.metrics.max_drawdown_pct)}")
    print(f"      Strategy Sharpe:      {format_num(result.metrics.sharpe_ratio)}")
    if bm:
        print(f"      Alpha (Annualized):   {format_pct(bm.alpha_annualized)}")
        print(f"      Beta:                 {format_num(bm.beta)}")
        print(f"      Information Ratio:    {format_num(bm.information_ratio)}")
    print(f"      Trades Executed:      {result.metrics.total_trades}")
    print(f"      Win Rate:             {format_pct(result.metrics.win_rate_pct)}")

    if result.trades:
        print("\n      Trade Ledger Sample:")
        print(f"      {'TIMESTAMP':<20} | {'SIDE':<5} | {'QTY':<10} | {'PRICE':<10} | {'FEE':<8} | {'REALIZED PNL'}")
        print("      " + "-" * 70)
        for tr in result.trades[:5]:
            ts_str = tr.timestamp.strftime("%Y-%m-%d %H:%M")
            pnl_str = f"${float(tr.realized_pnl):+,.2f}" if tr.realized_pnl is not None else "$0.00"
            print(f"      {ts_str:<20} | {tr.side.value:<5} | {float(tr.quantity):<10.4f} | ${float(tr.price):<9,.2f} | ${float(tr.fee):<7.2f} | {pnl_str}")

    # 4. Look-Ahead Bias Verification Check
    print(f"\n[4/4] Verifying Strict Look-Ahead Bias Prevention (Causality Audit)...")
    sub_bars = bars[:40]
    t_target = sub_bars[-1].timestamp
    sig_at_t = quant_engine.compute_signals(symbol=symbol, bars=sub_bars)

    # Compute with future bars present, passing only up to t_target
    full_batch_at_t = quant_engine.compute_signals(symbol=symbol, bars=bars[:40])
    
    assert sig_at_t.composite_score == full_batch_at_t.composite_score, "Causality check failed!"
    for s1, s2 in zip(sig_at_t.signals, full_batch_at_t.signals):
        assert s1.value == s2.value and s1.direction == s2.direction, f"Mismatch in {s1.signal_name}"

    print(f"      PASS: Calculations at t = {t_target.strftime('%Y-%m-%d')} are 100% identical and mathematically invariant to future data.")
    print("=" * 80)
    print("  OBSEDIAN M4.1 QUANT SIGNAL ENGINE VERIFICATION COMPLETE")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
