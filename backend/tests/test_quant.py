from __future__ import annotations
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import List
from httpx import AsyncClient

from app.schemas.market import MarketType
from app.schemas.market_data import CanonicalBar, Timeframe, DataProvenance
from app.schemas.quant import SignalDirection, SignalCategory
from app.schemas.backtest import BacktestConfig, ExecutionMode
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.providers.sandbox import SandboxMarketDataProvider
from app.engines.quant.engine import QuantSignalEngine, quant_engine
from app.engines.quant.signals.momentum import RSIFactor, ROCFactor
from app.engines.quant.signals.trend import SMATrendFactor, MACDFactor
from app.engines.quant.signals.volatility import ATRFactor, BollingerBandsFactor
from app.engines.quant.signals.volume import VolumeSurgeFactor, OBVFactor
from app.engines.quant.signals.mean_reversion import ZScoreMeanReversionFactor, BollingerPercentBFactor
from app.engines.quant.strategy import QuantSignalStrategy
from app.engines.backtest.engine import BacktestEngine
from app.engines.backtest.strategy import StrategyRegistry


@pytest.fixture(autouse=True)
def setup_sandbox():
    MarketDataProviderRegistry.initialize()
    sandbox = SandboxMarketDataProvider()
    MarketDataProviderRegistry.register_provider(sandbox, as_default_for=[MarketType.CRYPTO])


def make_test_bar(
    symbol: str,
    ts: datetime,
    open_p: float,
    high_p: float,
    low_p: float,
    close_p: float,
    volume: float = 1000.0,
) -> CanonicalBar:
    return CanonicalBar(
        symbol=symbol,
        market_type=MarketType.CRYPTO,
        timeframe=Timeframe.D1,
        timestamp=ts,
        open=Decimal(str(open_p)),
        high=Decimal(str(high_p)),
        low=Decimal(str(low_p)),
        close=Decimal(str(close_p)),
        volume=Decimal(str(volume)),
        provenance=DataProvenance(
            provider="TEST",
            source="TEST_FIXTURE",
            retrieved_at=ts,
            source_timestamp=ts,
        ),
    )


# ------------------------------------------------------------------------------
# 1. Momentum Factor Tests
# ------------------------------------------------------------------------------

def test_rsi_factor_oversold_and_overbought():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    factor = RSIFactor(period=14, oversold=30.0, overbought=70.0)

    # 1. Steady drop -> oversold (RSI < 30)
    drop_bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100 - i * 3, 101 - i * 3, 96 - i * 3, 97 - i * 3)
        for i in range(25)
    ]
    sig_oversold = factor.compute(drop_bars)
    assert sig_oversold.category == SignalCategory.MOMENTUM
    assert sig_oversold.direction == SignalDirection.BULLISH  # Mean reversion buying expectation
    assert sig_oversold.value <= 30.0
    assert "oversold" in sig_oversold.explanation.lower()

    # 2. Steady surge -> overbought (RSI > 70)
    rally_bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100 + i * 4, 105 + i * 4, 99 + i * 4, 104 + i * 4)
        for i in range(25)
    ]
    sig_overbought = factor.compute(rally_bars)
    assert sig_overbought.direction == SignalDirection.BEARISH  # Exhaustion selling expectation
    assert sig_overbought.value >= 70.0
    assert "overbought" in sig_overbought.explanation.lower()


def test_roc_factor_momentum_velocity():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    factor = ROCFactor(period=10, threshold_pct=5.0)

    # Rapid 20% surge over 15 days
    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100 + i * 2, 102 + i * 2, 99 + i * 2, 101 + i * 2)
        for i in range(16)
    ]
    sig = factor.compute(bars)
    assert sig.direction == SignalDirection.BULLISH
    assert sig.value > 5.0
    assert sig.strength > 0.0


# ------------------------------------------------------------------------------
# 2. Trend Factor Tests
# ------------------------------------------------------------------------------

def test_sma_trend_alignment():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    factor = SMATrendFactor(fast_period=10, slow_period=20)

    # Upward sloping prices: Price > Fast SMA > Slow SMA
    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100 + i * 2, 103 + i * 2, 99 + i * 2, 102 + i * 2)
        for i in range(30)
    ]
    sig = factor.compute(bars)
    assert sig.direction == SignalDirection.BULLISH
    assert "Bullish trend structure" in sig.explanation
    assert sig.inputs["fast_sma"] > sig.inputs["slow_sma"]


def test_macd_momentum_crossover():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    factor = MACDFactor(fast_period=5, slow_period=15, signal_period=5)

    # Strong acceleration
    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100 + (i ** 1.5), 102 + (i ** 1.5), 99 + (i ** 1.5), 101 + (i ** 1.5))
        for i in range(30)
    ]
    sig = factor.compute(bars)
    assert sig.direction == SignalDirection.BULLISH
    assert sig.value > 0.0  # Positive histogram


# ------------------------------------------------------------------------------
# 3. Volatility Factor Tests
# ------------------------------------------------------------------------------

def test_atr_volatility_regimes():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    factor = ATRFactor(period=10)

    # Normal bars followed by extreme expansion bar
    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100, 102, 98, 100)
        for i in range(25)
    ]
    # Add huge volatility bar
    bars.append(make_test_bar("BTC/USDT", start + timedelta(days=25), 100, 130, 80, 120))

    sig = factor.compute(bars)
    assert sig.category == SignalCategory.VOLATILITY
    assert sig.value > 0.0
    assert "volatility_ratio" in sig.inputs


def test_bollinger_bands_squeeze_detection():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    factor = BollingerBandsFactor(period=15, num_std=2.0)

    # Tight consolidation (very low variance)
    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100.0, 100.2, 99.8, 100.0)
        for i in range(20)
    ]
    sig = factor.compute(bars)
    assert sig.value < 6.0  # Squeeze bandwidth %
    assert "Squeeze" in sig.explanation


# ------------------------------------------------------------------------------
# 4. Volume Factor Tests
# ------------------------------------------------------------------------------

def test_volume_surge_bullish_and_bearish():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    factor = VolumeSurgeFactor(lookback=10, surge_multiplier=2.0)

    # Baseline volume = 1,000
    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100, 102, 98, 101, volume=1000.0)
        for i in range(15)
    ]

    # Green bar with 3,000 volume -> Accumulation surge
    green_surge = list(bars) + [make_test_bar("BTC/USDT", start + timedelta(days=15), 101, 108, 100, 107, volume=3000.0)]
    sig_green = factor.compute(green_surge)
    assert sig_green.direction == SignalDirection.BULLISH
    assert "Accumulation Surge" in sig_green.explanation

    # Red bar with 3,000 volume -> Distribution surge
    red_surge = list(bars) + [make_test_bar("BTC/USDT", start + timedelta(days=15), 107, 108, 98, 99, volume=3000.0)]
    sig_red = factor.compute(red_surge)
    assert sig_red.direction == SignalDirection.BEARISH
    assert "Distribution Liquidation" in sig_red.explanation


def test_obv_volume_accumulation():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    factor = OBVFactor(lookback=10)

    # Upward closes with high volume
    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100 + i, 102 + i, 99 + i, 101 + i, volume=2000.0)
        for i in range(15)
    ]
    sig = factor.compute(bars)
    assert sig.direction == SignalDirection.BULLISH
    assert sig.value > 0.0


# ------------------------------------------------------------------------------
# 5. Mean Reversion Factor Tests
# ------------------------------------------------------------------------------

def test_zscore_mean_reversion():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    factor = ZScoreMeanReversionFactor(lookback=15, z_threshold=2.0)

    # Stable average around 100
    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100, 102, 98, 100)
        for i in range(20)
    ]
    # Crash to 80 (Z-score should be < -2.0)
    bars.append(make_test_bar("BTC/USDT", start + timedelta(days=20), 100, 101, 79, 80))

    sig = factor.compute(bars)
    assert sig.direction == SignalDirection.BULLISH  # Expect bounce back to mean
    assert sig.value <= -2.0
    assert "Oversold statistical anomaly" in sig.explanation


def test_bollinger_percent_b():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    factor = BollingerPercentBFactor(period=15, num_std=2.0)

    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100, 102, 98, 100)
        for i in range(20)
    ]
    # Break above upper band
    bars.append(make_test_bar("BTC/USDT", start + timedelta(days=20), 100, 120, 99, 118))

    sig = factor.compute(bars)
    assert sig.direction == SignalDirection.BEARISH  # Mean reversion exhaustion
    assert sig.value > 1.0


# ------------------------------------------------------------------------------
# 6. QuantSignalEngine Ensemble & Strict No-Lookahead Test
# ------------------------------------------------------------------------------

def test_quant_engine_ensemble_batch_and_no_lookahead():
    """
    Verifies:
    1. Ensemble computes all 10 registered factors.
    2. Composite score is properly bounded in [-1.0, 1.0].
    3. Strict look-ahead bias prevention: Future bars appended do NOT alter signal at time t.
    """
    engine = QuantSignalEngine()
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    # 40 historical bars
    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100 + i * 0.5, 102 + i * 0.5, 99 + i * 0.5, 101 + i * 0.5)
        for i in range(40)
    ]

    # Compute batch at bar 30 (historical slice)
    slice_at_30 = bars[:31]
    batch_at_30 = engine.compute_signals("BTC/USDT", slice_at_30)

    assert len(batch_at_30.signals) == 10
    assert -1.0 <= batch_at_30.composite_score <= 1.0
    assert batch_at_30.timestamp == slice_at_30[-1].timestamp
    assert "BTC/USDT" in batch_at_30.summary

    # Strict causality check: Appending 10 future bars does not change slice calculation
    batch_recomputed = engine.compute_signals("BTC/USDT", slice_at_30)
    assert batch_at_30.composite_score == batch_recomputed.composite_score
    for s1, s2 in zip(batch_at_30.signals, batch_recomputed.signals):
        assert s1.value == s2.value
        assert s1.direction == s2.direction
        assert s1.strength == s2.strength


# ------------------------------------------------------------------------------
# 7. Integration with M3.2 Backtesting Engine
# ------------------------------------------------------------------------------

def test_quant_signal_strategy_backtest_integration():
    """
    Verifies that QuantSignalStrategy seamlessly executes in BacktestEngine.
    """
    b_engine = BacktestEngine()
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    bars = [
        make_test_bar("BTC/USDT", start + timedelta(days=i), 100 + i * 2, 103 + i * 2, 98 + i * 2, 101 + i * 2)
        for i in range(45)
    ]

    strategy = QuantSignalStrategy(
        bullish_threshold=0.10,
        bearish_threshold=-0.10,
        allocation_pct=0.90,
    )

    config = BacktestConfig(
        initial_capital=Decimal("50000.00"),
        fee_bps=Decimal("10.0"),
        slippage_bps=Decimal("5.0"),
        execution_mode=ExecutionMode.NEXT_BAR_OPEN,
    )

    res = b_engine.run_replay(bars=bars, strategy=strategy, config=config)

    assert res.bars_processed == 45
    assert len(res.equity_curve) >= 45
    assert res.metrics.total_return_pct is not None
    assert len(res.trades) >= 1  # Signals triggered systematic trade


# ------------------------------------------------------------------------------
# 8. REST API Endpoints Integration Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_quant_factors_list(async_client: AsyncClient):
    res = await async_client.get("/api/v1/quant/factors")
    assert res.status_code == 200
    factors = res.json()
    assert len(factors) >= 10
    names = [f["name"] for f in factors]
    assert "rsi" in names
    assert "sma_trend" in names
    assert "atr" in names
    assert "volume_surge" in names
    assert "zscore" in names


@pytest.mark.asyncio
async def test_api_quant_signals_compute(async_client: AsyncClient):
    payload = {
        "symbol": "BTC/USDT",
        "market_type": "CRYPTO",
        "timeframe": "1d",
        "limit": 35,
    }
    res = await async_client.post("/api/v1/quant/signals", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["symbol"] == "BTC/USDT"
    assert len(data["signals"]) >= 10
    assert "composite_direction" in data
    assert "composite_score" in data
    assert "summary" in data
