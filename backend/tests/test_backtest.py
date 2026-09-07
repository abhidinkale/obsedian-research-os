from __future__ import annotations
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from httpx import AsyncClient

from app.schemas.market import MarketType
from app.schemas.market_data import CanonicalBar, Timeframe, DataProvenance
from app.schemas.backtest import (
    OrderSide,
    OrderType,
    OrderStatus,
    ExecutionMode,
    BacktestConfig,
    OrderRequest,
    Order,
)
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.providers.sandbox import SandboxMarketDataProvider
from app.engines.backtest.portfolio import SimulatedPortfolio
from app.engines.backtest.execution import ExecutionModel
from app.engines.backtest.strategy import (
    BaseStrategy,
    StrategyContext,
    SMACrossoverStrategy,
    BuyAndHoldStrategy,
)
from app.engines.backtest.metrics import calculate_performance_metrics
from app.engines.backtest.engine import BacktestEngine


@pytest.fixture(autouse=True)
def setup_sandbox():
    MarketDataProviderRegistry.initialize()
    sandbox = SandboxMarketDataProvider()
    MarketDataProviderRegistry.register_provider(sandbox, as_default_for=[MarketType.CRYPTO])


def make_test_bar(timestamp: datetime, open_p: str, high_p: str, low_p: str, close_p: str, vol: str = "100") -> CanonicalBar:
    prov = DataProvenance(
        provider="TEST_PROVIDER",
        source="TEST_SOURCE",
        retrieved_at=timestamp,
        source_timestamp=timestamp,
    )
    return CanonicalBar(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        timeframe=Timeframe.D1,
        open=Decimal(open_p),
        high=Decimal(high_p),
        low=Decimal(low_p),
        close=Decimal(close_p),
        volume=Decimal(vol),
        timestamp=timestamp,
        provenance=prov,
    )


# ------------------------------------------------------------------------------
# 1. Portfolio Accounting Tests
# ------------------------------------------------------------------------------

def test_portfolio_buy_and_cash_deduction():
    portfolio = SimulatedPortfolio(initial_capital=Decimal("10000.00"))
    now = datetime.now(timezone.utc)

    # Buy 0.1 BTC at $50,000 with $5 fee
    trade = portfolio.process_fill(
        order_id="ORD-1",
        symbol="BTC/USDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.1"),
        fill_price=Decimal("50000.00"),
        fee=Decimal("5.00"),
        slippage=Decimal("2.50"),
        timestamp=now,
    )

    assert trade.side == OrderSide.BUY
    # Cash should be 10000 - (5000 + 5) = 4995.00
    assert portfolio.cash == Decimal("4995.00")
    pos = portfolio.get_position("BTC/USDT")
    assert pos.quantity == Decimal("0.1")
    assert pos.avg_cost == Decimal("50000.00")


def test_portfolio_multiple_buys_weighted_average_cost():
    portfolio = SimulatedPortfolio(initial_capital=Decimal("200000.00"))
    now = datetime.now(timezone.utc)

    # Buy 1 BTC at $50,000
    portfolio.process_fill(
        order_id="ORD-1", symbol="BTC/USDT", side=OrderSide.BUY,
        quantity=Decimal("1.0"), fill_price=Decimal("50000.00"), fee=Decimal("0"), slippage=Decimal("0"), timestamp=now
    )
    # Buy 1 BTC at $60,000
    portfolio.process_fill(
        order_id="ORD-2", symbol="BTC/USDT", side=OrderSide.BUY,
        quantity=Decimal("1.0"), fill_price=Decimal("60000.00"), fee=Decimal("0"), slippage=Decimal("0"), timestamp=now
    )

    pos = portfolio.get_position("BTC/USDT")
    assert pos.quantity == Decimal("2.0")
    # Weighted average cost = (50,000 + 60,000) / 2 = 55,000
    assert pos.avg_cost == Decimal("55000.00")


def test_portfolio_sell_realized_pnl_and_holdings():
    portfolio = SimulatedPortfolio(initial_capital=Decimal("10000.00"))
    now = datetime.now(timezone.utc)

    # Buy 1 BTC at $50,000
    portfolio.cash = Decimal("60000.00")
    portfolio.process_fill(
        order_id="ORD-1", symbol="BTC/USDT", side=OrderSide.BUY,
        quantity=Decimal("1.0"), fill_price=Decimal("50000.00"), fee=Decimal("10.00"), slippage=Decimal("0"), timestamp=now
    )

    # Sell 0.5 BTC at $60,000 (fee $6.00)
    trade_sell = portfolio.process_fill(
        order_id="ORD-2", symbol="BTC/USDT", side=OrderSide.SELL,
        quantity=Decimal("0.5"), fill_price=Decimal("60000.00"), fee=Decimal("6.00"), slippage=Decimal("0"), timestamp=now
    )

    # Proceeds: 0.5 * 60,000 = 30,000 - 6 = 29,994
    # Cost basis sold: 0.5 * 50,000 = 25,000
    # Realized PnL: 30,000 - 25,000 - 6 = 4,994.00
    assert trade_sell.realized_pnl == Decimal("4994.00")

    pos = portfolio.get_position("BTC/USDT")
    assert pos.quantity == Decimal("0.5")
    assert pos.avg_cost == Decimal("50000.00")
    assert pos.realized_pnl == Decimal("4994.00")


def test_portfolio_insufficient_cash_and_holdings_raise():
    portfolio = SimulatedPortfolio(initial_capital=Decimal("1000.00"))
    now = datetime.now(timezone.utc)

    # Buy exceeding cash
    with pytest.raises(ValueError) as exc:
        portfolio.process_fill(
            order_id="ORD-1", symbol="BTC/USDT", side=OrderSide.BUY,
            quantity=Decimal("1.0"), fill_price=Decimal("50000.00"), fee=Decimal("0"), slippage=Decimal("0"), timestamp=now
        )
    assert "Insufficient cash" in str(exc.value)

    # Sell without position
    with pytest.raises(ValueError) as exc:
        portfolio.process_fill(
            order_id="ORD-2", symbol="BTC/USDT", side=OrderSide.SELL,
            quantity=Decimal("1.0"), fill_price=Decimal("50000.00"), fee=Decimal("0"), slippage=Decimal("0"), timestamp=now
        )
    assert "Insufficient position" in str(exc.value)


# ------------------------------------------------------------------------------
# 2. Execution, Slippage & Fee Simulation Tests
# ------------------------------------------------------------------------------

def test_execution_slippage_and_fee_math():
    config = BacktestConfig(
        initial_capital=Decimal("100000.00"),
        fee_bps=Decimal("10.0"),       # 10 bps = 0.1%
        slippage_bps=Decimal("20.0"),  # 20 bps = 0.2%
    )
    exec_model = ExecutionModel(config)

    # Base price $50,000
    buy_fill, buy_slip = exec_model.calculate_fill_price(OrderSide.BUY, Decimal("50000.00"))
    # Buy slippage increases price: 50,000 * (1 + 0.002) = 50,100
    assert buy_fill == Decimal("50100.00")
    assert buy_slip == Decimal("100.00")

    sell_fill, sell_slip = exec_model.calculate_fill_price(OrderSide.SELL, Decimal("50000.00"))
    # Sell slippage decreases price: 50,000 * (1 - 0.002) = 49,900
    assert sell_fill == Decimal("49900.00")
    assert sell_slip == Decimal("100.00")

    # Fee on $50,000 notional at 10 bps = $50.00
    fee = exec_model.calculate_fee(Decimal("50000.00"))
    assert fee == Decimal("50.00")


def test_limit_order_execution_criteria():
    config = BacktestConfig(initial_capital=Decimal("100000.00"), fee_bps=Decimal("0"), slippage_bps=Decimal("0"))
    exec_model = ExecutionModel(config)
    portfolio = SimulatedPortfolio(initial_capital=Decimal("100000.00"))

    now = datetime.now(timezone.utc)
    bar = make_test_bar(now, open_p="50000", high_p="52000", low_p="48000", close_p="51000")

    # Limit Buy above Low: should fill
    order_buy_ok = Order(
        order_id="O1", symbol="BTC/USDT", side=OrderSide.BUY, order_type=OrderType.LIMIT,
        quantity=Decimal("1.0"), limit_price=Decimal("49000.00"), created_at=now
    )
    trade1 = exec_model.try_fill_order(order_buy_ok, bar, portfolio, fill_at_open=True)
    assert trade1 is not None
    assert order_buy_ok.status == OrderStatus.FILLED

    # Limit Buy below Low: should NOT fill
    order_buy_fail = Order(
        order_id="O2", symbol="BTC/USDT", side=OrderSide.BUY, order_type=OrderType.LIMIT,
        quantity=Decimal("1.0"), limit_price=Decimal("47000.00"), created_at=now
    )
    trade2 = exec_model.try_fill_order(order_buy_fail, bar, portfolio, fill_at_open=True)
    assert trade2 is None
    assert order_buy_fail.status == OrderStatus.PENDING


# ------------------------------------------------------------------------------
# 3. Look-Ahead Bias Prevention Tests
# ------------------------------------------------------------------------------

def test_strict_look_ahead_bias_prevention():
    """
    Verifies that:
    1. Signal generated at Bar t close is NOT filled at Bar t open or close.
    2. The order is strictly filled on Bar t+1 Open.
    3. Strategy history contains zero information about future bars.
    """
    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 3, 0, 0, tzinfo=timezone.utc)

    bar0 = make_test_bar(t0, open_p="100", high_p="105", low_p="95", close_p="102")
    bar1 = make_test_bar(t1, open_p="103", high_p="110", low_p="101", close_p="108")
    bar2 = make_test_bar(t2, open_p="109", high_p="115", low_p="107", close_p="114")

    # Mock strategy that checks visible history length
    class StrictNoLookAheadStrategy(BaseStrategy):
        def __init__(self):
            super().__init__(name="no_lookahead_checker")
            self.history_lens = []

        def on_bar(self, bar: CanonicalBar, ctx: StrategyContext):
            # Record length of visible history
            self.history_lens.append(len(ctx.history))
            # Check timestamps in visible history are <= current bar timestamp
            for h in ctx.history:
                assert h.timestamp <= bar.timestamp, "Look-ahead violation: future timestamp visible!"

            if bar.timestamp == t0:
                # Submit Buy on Bar 0 close
                return [OrderRequest(symbol=bar.symbol, side=OrderSide.BUY, order_type=OrderType.MARKET, quantity=Decimal("1.0"))]
            return []

    strat = StrictNoLookAheadStrategy()
    engine = BacktestEngine(config=BacktestConfig(initial_capital=Decimal("1000.00"), fee_bps=Decimal("0"), slippage_bps=Decimal("0")))
    res = engine.run_replay([bar0, bar1, bar2], strategy=strat)

    # History was bounded strictly to current bar
    assert strat.history_lens == [1, 2, 3]

    # Exactly 1 trade executed
    assert len(res.trades) == 1
    trade = res.trades[0]
    # Trade must have executed at Bar 1 Open price ($103), NOT Bar 0 Open ($100) or Bar 0 Close ($102)!
    assert trade.timestamp == t1
    assert trade.price == Decimal("103")


# ------------------------------------------------------------------------------
# 4. Determinism & Reproducibility Tests
# ------------------------------------------------------------------------------

def test_deterministic_and_reproducible_backtest():
    """Verifies that running identical backtests produces bit-for-bit identical results."""
    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    bars = []
    prices = [50000, 51000, 49000, 52000, 53000, 51500, 54000, 56000, 55000, 58000]
    for i, p in enumerate(prices):
        t = t0 + timedelta(days=i)
        bars.append(make_test_bar(t, str(p - 200), str(p + 300), str(p - 400), str(p)))

    config = BacktestConfig(initial_capital=Decimal("100000.00"), fee_bps=Decimal("10.0"), slippage_bps=Decimal("5.0"))
    engine = BacktestEngine(config=config)

    res1 = engine.run_replay(bars, strategy=SMACrossoverStrategy(fast_period=2, slow_period=4))
    res2 = engine.run_replay(bars, strategy=SMACrossoverStrategy(fast_period=2, slow_period=4))

    assert res1.metrics.ending_capital == res2.metrics.ending_capital
    assert res1.metrics.total_return_pct == res2.metrics.total_return_pct
    assert res1.metrics.max_drawdown_pct == res2.metrics.max_drawdown_pct
    assert len(res1.trades) == len(res2.trades)
    for t1, t2 in zip(res1.trades, res2.trades):
        assert t1.price == t2.price
        assert t1.quantity == t2.quantity
        assert t1.realized_pnl == t2.realized_pnl


# ------------------------------------------------------------------------------
# 5. Performance Metrics Mathematics Verification
# ------------------------------------------------------------------------------

def test_performance_metrics_calculations():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 2, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 3, tzinfo=timezone.utc)

    # Initial 100k -> Day 1: 110k -> Day 2: 105k
    curve = [
        make_test_bar(t0, "100", "100", "100", "100"),  # dummy
    ]
    from app.schemas.backtest import EquityPoint
    eq_points = [
        EquityPoint(timestamp=t0, cash=Decimal("100000"), holdings_value=Decimal("0"), total_equity=Decimal("100000"), drawdown_pct=Decimal("0"), peak_equity=Decimal("100000")),
        EquityPoint(timestamp=t1, cash=Decimal("110000"), holdings_value=Decimal("0"), total_equity=Decimal("110000"), drawdown_pct=Decimal("0"), peak_equity=Decimal("110000")),
        EquityPoint(timestamp=t2, cash=Decimal("105000"), holdings_value=Decimal("0"), total_equity=Decimal("105000"), drawdown_pct=Decimal("4.55"), peak_equity=Decimal("110000")),
    ]

    metrics = calculate_performance_metrics(
        equity_curve=eq_points,
        trades=[],
        initial_capital=Decimal("100000.00"),
        total_fees_paid=Decimal("50.00"),
    )

    assert metrics.initial_capital == Decimal("100000.00")
    assert metrics.ending_capital == Decimal("105000.00")
    assert metrics.net_profit == Decimal("5000.00")
    assert metrics.total_return_pct == Decimal("5.00")
    assert metrics.max_drawdown_pct == Decimal("4.55")
    assert metrics.total_fees_paid == Decimal("50.00")


# ------------------------------------------------------------------------------
# 6. API Endpoints Integration Test
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_list_backtest_strategies(async_client: AsyncClient):
    res = await async_client.get("/api/v1/backtest/strategies")
    assert res.status_code == 200
    data = res.json()
    assert len(data) >= 2
    names = [s["name"] for s in data]
    assert "sma_crossover" in names
    assert "buy_and_hold" in names


@pytest.mark.asyncio
async def test_api_run_backtest_endpoint(async_client: AsyncClient):
    payload = {
        "symbol": "BTC/USDT",
        "market_type": "CRYPTO",
        "timeframe": "1d",
        "limit": 15,
        "strategy_name": "buy_and_hold",
        "config": {
            "initial_capital": 50000.00,
            "fee_bps": 10.0,
            "slippage_bps": 5.0
        }
    }
    res = await async_client.post("/api/v1/backtest/run", json=payload)
    if res.status_code != 200:
        print("ERROR BODY:", res.text)
    assert res.status_code == 200
    data = res.json()
    assert data["symbol"] == "BTC/USDT"
    assert data["strategy_name"] == "buy_and_hold"
    assert "metrics" in data
    assert "trades" in data
    assert Decimal(str(data["metrics"]["initial_capital"])) == Decimal("50000.00")
