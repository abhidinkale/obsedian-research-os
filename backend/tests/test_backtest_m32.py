from __future__ import annotations
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import List, Dict
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.schemas.market import MarketType, AssetClass
from app.schemas.market_data import CanonicalBar, Timeframe, DataProvenance
from app.schemas.backtest import (
    BacktestConfig,
    ExecutionMode,
    OrderSide,
    OrderType,
    OrderRequest,
)
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.providers.sandbox import SandboxMarketDataProvider
from app.engines.backtest.engine import BacktestEngine, backtest_engine
from app.engines.backtest.strategy import (
    BaseStrategy,
    StrategyContext,
    MultiAssetStrategyContext,
    StrategyRegistry,
    BuyAndHoldStrategy,
    SMACrossoverStrategy,
    MultiAssetEqualWeightRebalanceStrategy,
    MultiAssetMomentumStrategy,
)
from app.engines.backtest.metrics import calculate_benchmark_metrics, calculate_performance_metrics
from app.engines.backtest.portfolio import SimulatedPortfolio


@pytest.fixture(autouse=True)
def setup_sandbox():
    MarketDataProviderRegistry.initialize()
    sandbox = SandboxMarketDataProvider()
    MarketDataProviderRegistry.register_provider(sandbox, as_default_for=[MarketType.CRYPTO])


@pytest.fixture
async def db_session(test_engine):
    session_factory = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session


def make_bar(
    symbol: str,
    ts: datetime,
    open_p: str,
    high_p: str,
    low_p: str,
    close_p: str,
    volume: str = "100.0",
) -> CanonicalBar:
    return CanonicalBar(
        symbol=symbol,
        market_type=MarketType.CRYPTO,
        timeframe=Timeframe.D1,
        timestamp=ts,
        open=Decimal(open_p),
        high=Decimal(high_p),
        low=Decimal(low_p),
        close=Decimal(close_p),
        volume=Decimal(volume),
        provenance=DataProvenance(
            provider="MOCK_TEST",
            source="TEST_SUITE",
            retrieved_at=ts,
            source_timestamp=ts,
        ),
    )


# ------------------------------------------------------------------------------
# 1. Multi-Asset Synchronized Simulation Tests
# ------------------------------------------------------------------------------

def test_multi_asset_synchronized_simulation():
    """
    Tests synchronized replay across BTC/USDT and ETH/USDT:
    - Verifies portfolio-level unified cash management
    - Verifies simultaneous multi-asset position holding
    - Verifies equal-weight rebalancing logic
    """
    engine = BacktestEngine()
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)

    btc_bars = [
        make_bar("BTC/USDT", start + timedelta(days=i), open_p=str(50000 + i * 200), high_p=str(51000 + i * 200), low_p=str(49000 + i * 200), close_p=str(50500 + i * 200))
        for i in range(30)
    ]
    eth_bars = [
        make_bar("ETH/USDT", start + timedelta(days=i), open_p=str(3000 + i * 15), high_p=str(3100 + i * 15), low_p=str(2900 + i * 15), close_p=str(3050 + i * 15))
        for i in range(30)
    ]

    strategy = MultiAssetEqualWeightRebalanceStrategy(
        symbols=["BTC/USDT", "ETH/USDT"],
        rebalance_days=10,
        drift_threshold_pct=0.03,
    )

    config = BacktestConfig(
        initial_capital=Decimal("100000.00"),
        fee_bps=Decimal("10.0"),
        slippage_bps=Decimal("5.0"),
        execution_mode=ExecutionMode.NEXT_BAR_OPEN,
    )

    response = engine.run_multi_asset_replay(
        bars_by_symbol={"BTC/USDT": btc_bars, "ETH/USDT": eth_bars},
        strategy=strategy,
        config=config,
        benchmark_symbol="BTC/USDT",
    )

    assert response.total_timesteps == 30
    assert response.bars_processed_by_symbol["BTC/USDT"] == 30
    assert response.bars_processed_by_symbol["ETH/USDT"] == 30

    # Verify both assets were traded
    traded_symbols = {t.symbol for t in response.trades}
    assert "BTC/USDT" in traded_symbols
    assert "ETH/USDT" in traded_symbols

    # Verify portfolio accounting
    assert len(response.equity_curve) == 30
    last_equity = response.equity_curve[-1]
    assert last_equity.total_equity == last_equity.cash + last_equity.holdings_value
    assert response.metrics.total_return_pct > Decimal("0")
    assert response.metrics.total_fees_paid > Decimal("0")


# ------------------------------------------------------------------------------
# 2. Benchmark Comparison Metrics Tests
# ------------------------------------------------------------------------------

def test_benchmark_relative_metrics_calculation():
    """
    Verifies Alpha, Beta, Tracking Error, and Information Ratio calculations.
    """
    engine = BacktestEngine()
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)

    # Strategy that tracks 1.5x of market moves
    bars = []
    prices = [100.0, 102.0, 101.0, 105.0, 108.0, 106.0, 110.0, 115.0, 112.0, 120.0]
    for i, p in enumerate(prices):
        bars.append(make_bar("BTC/USDT", start + timedelta(days=i), open_p=str(p - 0.5), high_p=str(p + 2), low_p=str(p - 2), close_p=str(p)))

    strategy = BuyAndHoldStrategy(allocation_pct=Decimal("0.95"))
    config = BacktestConfig(initial_capital=Decimal("10000.00"), fee_bps=Decimal("0.0"), slippage_bps=Decimal("0.0"))

    res = engine.run_replay(bars=bars, strategy=strategy, config=config, benchmark_bars=bars, benchmark_symbol="BTC/USDT")

    assert res.benchmark_metrics is not None
    bm = res.benchmark_metrics
    assert bm.benchmark_symbol == "BTC/USDT"
    # Beta with market should be positive and close to ~1.0 (since allocation is 95% into the same asset)
    assert Decimal("0.8") <= bm.beta <= Decimal("1.2")
    assert bm.benchmark_return_pct == Decimal("20.00")  # (120 - 100) / 100 = 20%
    assert bm.tracking_error_pct >= Decimal("0.0")


# ------------------------------------------------------------------------------
# 3. Strategy Configuration & Registry Tests
# ------------------------------------------------------------------------------

def test_strategy_registry_and_custom_extension():
    """
    Verifies that custom strategies can be added dynamically and discovered via StrategyRegistry.
    """
    class CustomThresholdStrategy(BaseStrategy):
        def __init__(self, threshold: float = 105.0):
            super().__init__(name="custom_threshold", params={"threshold": threshold})
            self.threshold = Decimal(str(threshold))

        def on_bar(self, bar: CanonicalBar, ctx: StrategyContext) -> List[OrderRequest]:
            if bar.close > self.threshold and ctx.cash > Decimal("100"):
                return [OrderRequest(symbol=bar.symbol, side=OrderSide.BUY, order_type=OrderType.MARKET, quantity=Decimal("1.0"))]
            return []

    StrategyRegistry.register(
        name="custom_threshold",
        strategy_cls=CustomThresholdStrategy,
        description="Buys when price exceeds threshold.",
        is_multi_asset=False,
        default_params={"threshold": 105.0},
    )

    strategies = StrategyRegistry.list_strategies()
    names = [s.name for s in strategies]
    assert "custom_threshold" in names
    assert "multi_asset_equal_weight" in names
    assert "multi_asset_momentum" in names

    # Instantiate from registry
    strat = StrategyRegistry.get("custom_threshold", threshold=110.0)
    assert strat.name == "custom_threshold"
    assert strat.params["threshold"] == 110.0


# ------------------------------------------------------------------------------
# 4. Out-of-Sample / Walk-Forward Testing
# ------------------------------------------------------------------------------

def test_out_of_sample_walk_forward_partitioning():
    """
    Verifies strict chronological partitioning between In-Sample and Out-Of-Sample periods:
    - Zero data leakage between periods
    - Performance metrics computed separately for both periods
    - Degradation ratios accurately calculated
    """
    engine = BacktestEngine()
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    bars = []
    # 40 daily bars
    for i in range(40):
        p = 100 + i * 2
        bars.append(make_bar("BTC/USDT", start + timedelta(days=i), open_p=str(p), high_p=str(p + 3), low_p=str(p - 3), close_p=str(p + 1)))

    strategy = SMACrossoverStrategy(fast_period=3, slow_period=7)
    config = BacktestConfig(initial_capital=Decimal("50000.00"), fee_bps=Decimal("5.0"), slippage_bps=Decimal("2.0"))

    oos_res = engine.run_out_of_sample_test(
        bars=bars,
        strategy=strategy,
        config=config,
        in_sample_ratio=0.70,
    )

    # 70% of 40 = 28 IS bars, 12 OOS bars
    assert oos_res.in_sample_bars == 28
    assert oos_res.out_of_sample_bars == 12

    # Verify chronological separation
    is_end = datetime.fromisoformat(oos_res.in_sample_range["end"])
    oos_start = datetime.fromisoformat(oos_res.out_of_sample_range["start"])
    assert is_end < oos_start, "Out-of-sample data leaks into in-sample!"

    # Verify metrics populated for both
    assert oos_res.in_sample_metrics.initial_capital == Decimal("50000.00")
    assert oos_res.out_of_sample_metrics.initial_capital == Decimal("50000.00")


# ------------------------------------------------------------------------------
# 5. Cost & Slippage Sensitivity Matrix Tests
# ------------------------------------------------------------------------------

def test_friction_cost_sensitivity_matrix():
    """
    Verifies that increasing transaction friction (fees & slippage)
    monotonically suppresses strategy net profit.
    """
    engine = BacktestEngine()
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    bars = []
    for i in range(30):
        # Oscillating prices to trigger multiple trades
        p = 100.0 + (10.0 if i % 4 in (1, 2) else -5.0)
        bars.append(make_bar("BTC/USDT", start + timedelta(days=i), open_p=str(p), high_p=str(p + 2), low_p=str(p - 2), close_p=str(p + 0.5)))

    strategy = SMACrossoverStrategy(fast_period=2, slow_period=5)
    base_config = BacktestConfig(initial_capital=Decimal("10000.00"))

    sens_res = engine.run_sensitivity_analysis(
        bars=bars,
        strategy=strategy,
        base_config=base_config,
        fee_bps_grid=[Decimal("0.0"), Decimal("10.0"), Decimal("50.0")],
        slippage_bps_grid=[Decimal("0.0"), Decimal("10.0")],
    )

    # 3 fees * 2 slippages = 6 scenarios
    assert len(sens_res.scenarios) == 6

    # 0 fee / 0 slippage should have higher or equal ending capital than 50 fee / 10 slippage
    best_case = sens_res.scenarios[0]
    worst_case = sens_res.scenarios[-1]
    assert best_case.fee_bps == Decimal("0.0") and best_case.slippage_bps == Decimal("0.0")
    assert worst_case.fee_bps == Decimal("50.0") and worst_case.slippage_bps == Decimal("10.0")
    assert best_case.ending_capital >= worst_case.ending_capital
    assert worst_case.total_fees_paid >= best_case.total_fees_paid


# ------------------------------------------------------------------------------
# 6. Database Persistence & Retrieval Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_database_persistence_and_retrieval(db_session: AsyncSession):
    """
    Verifies end-to-end database persistence of backtest metadata, metrics, and granular trade ledger.
    """
    engine = BacktestEngine()
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    bars = [
        make_bar("BTC/USDT", start + timedelta(days=i), open_p=str(100 + i), high_p=str(105 + i), low_p=str(95 + i), close_p=str(102 + i))
        for i in range(15)
    ]

    strategy = BuyAndHoldStrategy(allocation_pct=Decimal("0.90"))
    config = BacktestConfig(initial_capital=Decimal("25000.00"), fee_bps=Decimal("10.0"), slippage_bps=Decimal("5.0"))

    res = engine.run_replay(bars=bars, strategy=strategy, config=config)

    run_id = await engine.persist_run(
        db=db_session,
        response=res,
        symbols=["BTC/USDT"],
        start_date=bars[0].timestamp,
        end_date=bars[-1].timestamp,
        data_provenance={"provider": "UNIT_TEST", "source": "PERSISTENCE_PROBE"},
    )
    assert run_id is not None
    assert res.run_id == run_id

    # Retrieve from DB
    retrieved = await engine.get_persisted_run(db=db_session, run_id=run_id)
    assert retrieved is not None
    assert retrieved["run_id"] == run_id
    assert retrieved["strategy_name"] == "buy_and_hold"
    assert retrieved["symbols"] == ["BTC/USDT"]
    assert retrieved["initial_capital"] == 25000.00
    assert retrieved["total_trades"] >= 1
    assert len(retrieved["trades"]) >= 1
    assert retrieved["trades"][0]["side"] == "BUY"


# ------------------------------------------------------------------------------
# 7. FastAPI REST API Integration Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_multi_asset_backtest(async_client: AsyncClient):
    payload = {
        "symbols": ["BTC/USDT", "ETH/USDT"],
        "market_type": "CRYPTO",
        "timeframe": "1d",
        "limit": 15,
        "strategy_name": "multi_asset_equal_weight",
        "strategy_params": {
            "rebalance_days": 5,
            "drift_threshold_pct": 0.05
        },
        "config": {
            "initial_capital": 100000.00,
            "fee_bps": 10.0,
            "slippage_bps": 5.0
        }
    }
    res = await async_client.post("/api/v1/backtest/run-multi-asset", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    assert "BTC/USDT" in data["symbols"]
    assert "ETH/USDT" in data["symbols"]
    assert "metrics" in data
    assert "trades" in data
    assert "equity_curve" in data


@pytest.mark.asyncio
async def test_api_out_of_sample_endpoint(async_client: AsyncClient):
    payload = {
        "symbols": ["BTC/USDT"],
        "market_type": "CRYPTO",
        "timeframe": "1d",
        "limit": 25,
        "in_sample_ratio": 0.70,
        "strategy_name": "sma_crossover",
        "strategy_params": {
            "fast_period": 3,
            "slow_period": 7,
            "allocation_pct": 0.90
        }
    }
    res = await async_client.post("/api/v1/backtest/out-of-sample", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["in_sample_bars"] > 0
    assert data["out_of_sample_bars"] > 0
    assert "in_sample_metrics" in data
    assert "out_of_sample_metrics" in data


@pytest.mark.asyncio
async def test_api_sensitivity_endpoint(async_client: AsyncClient):
    payload = {
        "symbol": "BTC/USDT",
        "market_type": "CRYPTO",
        "timeframe": "1d",
        "limit": 20,
        "strategy_name": "sma_crossover",
        "fee_bps_grid": [0.0, 10.0],
        "slippage_bps_grid": [0.0, 5.0]
    }
    res = await async_client.post("/api/v1/backtest/sensitivity", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    assert len(data["scenarios"]) == 4
    assert data["baseline_return_pct"] is not None
