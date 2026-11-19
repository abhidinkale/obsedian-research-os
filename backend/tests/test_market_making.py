import pytest
from decimal import Decimal
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from app.schemas.market import MarketType
from app.schemas.market_making import (
    OrderBookDepth,
    OrderBookLevel,
    QuotingStatus,
    BasketComponent,
    ArbitrageAction,
    SimulationConfig,
)
from app.engines.market_making.fair_value import FairValuePricingEngine
from app.engines.market_making.basket_arbitrage import BasketArbitrageEngine
from app.engines.market_making.guardian import GuardianAgent
from fastapi import FastAPI
from app.engines.market_making.simulator import MarketMakingSimulator
from app.api.v1.endpoints.market_making import router as market_making_router

test_app = FastAPI()
test_app.include_router(market_making_router, prefix="/api/v1")


# ---------------------------------------------------------------------------
# 1. Order Book Schema & Metrics Tests
# ---------------------------------------------------------------------------

def test_order_book_metrics():
    """Verify order book depth metrics: mid-price, micro-price, and imbalance."""
    book = OrderBookDepth(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        bids=[
            OrderBookLevel(price=Decimal("99.90"), quantity=Decimal("3.0")),
            OrderBookLevel(price=Decimal("99.80"), quantity=Decimal("5.0")),
        ],
        asks=[
            OrderBookLevel(price=Decimal("100.10"), quantity=Decimal("1.0")),
            OrderBookLevel(price=Decimal("100.20"), quantity=Decimal("4.0")),
        ],
    )

    assert book.best_bid == Decimal("99.90")
    assert book.best_ask == Decimal("100.10")
    assert book.mid_price == Decimal("100.00")
    assert book.spread == Decimal("0.20")
    assert round(book.spread_bps, 2) == 20.00

    # Imbalance: (bid_vol - ask_vol) / (bid_vol + ask_vol) = (3 - 1) / (3 + 1) = 0.50
    assert round(book.order_book_imbalance, 4) == 0.50

    # Micro-price: (3.0 * 100.10 + 1.0 * 99.90) / 4.0 = 400.20 / 4.0 = 100.05
    assert book.micro_price == Decimal("100.05")


def test_crossed_order_book_rejected():
    """Verify crossed book (bid >= ask) raises validation error."""
    with pytest.raises(ValueError, match="Crossed or locked order book"):
        OrderBookDepth(
            symbol="BTC/USDT",
            bids=[OrderBookLevel(price=Decimal("100.50"), quantity=Decimal("1.0"))],
            asks=[OrderBookLevel(price=Decimal("100.20"), quantity=Decimal("1.0"))],
        )


# ---------------------------------------------------------------------------
# 2. Fair Value & Inventory Skewing Engine Tests
# ---------------------------------------------------------------------------

def test_inventory_skew_directional_behavior():
    """
    Avellaneda-Stoikov Inventory Skew Verification:
    - Long inventory shifts reservation price down (incentivizing selling, discouraging buying).
    - Short inventory shifts reservation price up (incentivizing buying, discouraging selling).
    """
    engine = FairValuePricingEngine(default_spread_bps=20.0, risk_aversion=1.0, default_volatility=0.05)

    book = OrderBookDepth(
        symbol="ETH/USDT",
        bids=[OrderBookLevel(price=Decimal("100.00"), quantity=Decimal("1.0"))],
        asks=[OrderBookLevel(price=Decimal("100.20"), quantity=Decimal("1.0"))],
    )

    # 1. Neutral inventory (q = 0)
    quote_neutral = engine.generate_quote(book=book, current_inventory=Decimal("0"), inventory_limit=Decimal("10.0"))

    # 2. Heavy Long inventory (q = +8.0)
    quote_long = engine.generate_quote(book=book, current_inventory=Decimal("8.0"), inventory_limit=Decimal("10.0"))

    # 3. Heavy Short inventory (q = -8.0)
    quote_short = engine.generate_quote(book=book, current_inventory=Decimal("-8.0"), inventory_limit=Decimal("10.0"))

    # Long inventory quotes should be lower than neutral quotes
    assert quote_long.bid_price < quote_neutral.bid_price
    assert quote_long.ask_price < quote_neutral.ask_price

    # Short inventory quotes should be higher than neutral quotes
    assert quote_short.bid_price > quote_neutral.bid_price
    assert quote_short.ask_price > quote_neutral.ask_price

    # Quoted bid strictly below ask for all
    assert quote_neutral.bid_price < quote_neutral.ask_price
    assert quote_long.bid_price < quote_long.ask_price
    assert quote_short.bid_price < quote_short.ask_price


def test_inventory_boundary_limits():
    """Verify that hitting the inventory limit suppresses quoting on that side."""
    engine = FairValuePricingEngine()
    book = OrderBookDepth(
        symbol="SOL/USDT",
        bids=[OrderBookLevel(price=Decimal("50.00"), quantity=Decimal("1.0"))],
        asks=[OrderBookLevel(price=Decimal("50.10"), quantity=Decimal("1.0"))],
    )

    # Max long reached -> bid_quantity should be suppressed
    quote_max_long = engine.generate_quote(book=book, current_inventory=Decimal("10.0"), inventory_limit=Decimal("10.0"))
    assert quote_max_long.status == QuotingStatus.THROTTLED
    assert quote_max_long.bid_quantity == Decimal("0.0001")  # suppressed placeholder for valid decimal
    assert "bid quoting suppressed" in quote_max_long.diagnostics.get("inventory_limit_notice", "")

    # Max short reached -> ask_quantity should be suppressed
    quote_max_short = engine.generate_quote(book=book, current_inventory=Decimal("-10.0"), inventory_limit=Decimal("10.0"))
    assert quote_max_short.status == QuotingStatus.THROTTLED
    assert "ask quoting suppressed" in quote_max_short.diagnostics.get("inventory_limit_notice", "")


# ---------------------------------------------------------------------------
# 3. Jane Street Basket / ETF Arbitrage Engine Tests
# ---------------------------------------------------------------------------

def test_basket_arbitrage_discount_opportunity():
    """
    Basket trades at discount to NAV:
    Components NAV = 1 * $50 + 2 * $25 = $100.
    Basket Market Price = $99.50.
    Discount = 50 bps. After 8 bps friction, net profit ~ 42 bps.
    Action: BUY_BASKET_SELL_COMPONENTS.
    """
    arb_engine = BasketArbitrageEngine(min_arbitrage_threshold_bps=8.0, fee_rate_bps=3.0, slippage_allowance_bps=2.0)

    components = [
        BasketComponent(symbol="ASSET_A", weight=Decimal("1.0"), current_price=Decimal("50.00")),
        BasketComponent(symbol="ASSET_B", weight=Decimal("2.0"), current_price=Decimal("25.00")),
    ]

    opp = arb_engine.evaluate_arbitrage(
        basket_symbol="TECH_ETF",
        basket_market_price=Decimal("99.50"),
        components=components,
    )

    assert opp.synthetic_nav == Decimal("100.00")
    assert opp.mispricing_bps == -50.0
    assert opp.action == ArbitrageAction.BUY_BASKET_SELL_COMPONENTS
    assert opp.net_profit_bps > Decimal("40.0")
    assert opp.confidence > 0.5


def test_basket_arbitrage_fair_pricing():
    """Verify that minimal basis within buffer emits NO_ARBITRAGE."""
    arb_engine = BasketArbitrageEngine(min_arbitrage_threshold_bps=10.0)

    components = [
        BasketComponent(symbol="ASSET_A", weight=Decimal("1.0"), current_price=Decimal("100.00")),
    ]

    opp = arb_engine.evaluate_arbitrage(
        basket_symbol="SOLO_ETF",
        basket_market_price=Decimal("100.05"),  # 5 bps difference
        components=components,
    )

    assert opp.action == ArbitrageAction.NO_ARBITRAGE
    assert opp.net_profit_bps == 0.0


def test_adr_arbitrage_discount_opportunity():
    """
    ADR dual-listing mispricing:
    Local stock trades at $100.00.
    ADR trades at $99.40 (1:1 conversion ratio).
    ADR is at 60 bps discount. Net profit ~ 54.5 bps after 5.5 bps costs.
    Action: BUY_ADR_SELL_LOCAL.
    """
    from app.engines.market_making.adr_arbitrage import adr_arbitrage_engine, ADRArbitrageAction

    opp = adr_arbitrage_engine.evaluate_arbitrage(
        local_symbol="VALE_LOC",
        adr_symbol="VALE_ADR",
        local_price=Decimal("100.00"),
        adr_price=Decimal("99.40"),
        conversion_ratio=Decimal("1.0"),
    )

    assert opp.mispricing_bps == -60.0
    assert opp.action == ADRArbitrageAction.BUY_ADR_SELL_LOCAL
    assert opp.net_profit_bps > Decimal("50.0")
    assert opp.confidence > 0.5


# ---------------------------------------------------------------------------
# 4. 24/7 Agentic Guardian Tests
# ---------------------------------------------------------------------------

def test_guardian_normal_conditions():
    guardian = GuardianAgent()
    assessment = guardian.assess_risk(
        symbol="BTC/USDT",
        current_inventory=Decimal("1.0"),
        inventory_limit=Decimal("10.0"),
        recent_adverse_selection_bps=2.0,
        current_volatility_pct=1.5,
    )

    assert assessment.status == QuotingStatus.ACTIVE
    assert assessment.action == "PROCEED"
    assert not assessment.kill_switch_triggered


def test_guardian_toxic_flow_kill_switch():
    """Adverse selection above tolerance triggers hard kill switch."""
    guardian = GuardianAgent(max_adverse_selection_bps=10.0)
    assessment = guardian.assess_risk(
        symbol="BTC/USDT",
        current_inventory=Decimal("2.0"),
        inventory_limit=Decimal("10.0"),
        recent_adverse_selection_bps=15.0,  # 15 bps toxic adverse flow
    )

    assert assessment.status == QuotingStatus.KILL_SWITCH_ACTIVE
    assert assessment.action == "CANCEL_ALL_QUOTES"
    assert assessment.kill_switch_triggered is True
    assert any("Toxic flow detected" in r for r in assessment.reasons)


def test_guardian_directional_pressure_throttling():
    """Consecutive one-sided fills triggers quote throttling."""
    guardian = GuardianAgent(max_consecutive_one_sided_fills=4)
    assessment = guardian.assess_risk(
        symbol="BTC/USDT",
        current_inventory=Decimal("3.0"),
        inventory_limit=Decimal("10.0"),
        consecutive_one_sided_fills=5,
    )

    assert assessment.status == QuotingStatus.THROTTLED
    assert assessment.action == "WIDEN_SPREADS"
    assert any("Directional pressure detected" in r for r in assessment.reasons)


# ---------------------------------------------------------------------------
# 5. Full Matching Simulator Tests
# ---------------------------------------------------------------------------

def test_market_making_simulator_run():
    """Verify end-to-end simulation generates realistic executions and telemetry."""
    simulator = MarketMakingSimulator()
    cfg = SimulationConfig(
        symbol="ETH/USDT",
        initial_cash=Decimal("50000.00"),
        num_ticks=60,
        base_spread_bps=15.0,
        inventory_limit=Decimal("5.0"),
    )

    summary = simulator.run_simulation(config=cfg, random_seed=123)

    assert summary.symbol == "ETH/USDT"
    assert summary.total_ticks == 60
    assert summary.total_trades > 0
    assert summary.final_portfolio_value > Decimal("0")
    assert len(summary.ticks) == 60
    assert summary.max_inventory_reached <= cfg.inventory_limit * Decimal("2")


# ---------------------------------------------------------------------------
# 6. REST API Endpoint Integration Tests
# ---------------------------------------------------------------------------

def test_api_quote_endpoint():
    client = TestClient(test_app)
    payload = {
        "book": {
            "symbol": "BTC/USDT",
            "market_type": "CRYPTO",
            "bids": [{"price": "99.90", "quantity": "2.0"}],
            "asks": [{"price": "100.10", "quantity": "2.0"}],
        },
        "current_inventory": "1.0",
        "inventory_limit": "10.0",
        "target_spread_bps": 10.0,
    }

    response = client.post("/api/v1/market-making/quote", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["symbol"] == "BTC/USDT"
    assert float(data["bid_price"]) < float(data["ask_price"])
    assert data["status"] == "ACTIVE"


def test_api_basket_arbitrage_endpoint():
    client = TestClient(test_app)
    payload = {
        "basket_symbol": "CRYPTO_TOP3",
        "basket_market_price": "105.00",
        "components": [
            {"symbol": "BTC", "weight": "0.5", "current_price": "100.00"},
            {"symbol": "ETH", "weight": "0.5", "current_price": "100.00"},
        ],
    }

    response = client.post("/api/v1/market-making/basket-arbitrage", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert float(data["synthetic_nav"]) == 100.0
    assert data["action"] == "SELL_BASKET_BUY_COMPONENTS"
    assert data["net_profit_bps"] > 0


def test_api_simulate_endpoint():
    client = TestClient(test_app)
    payload = {
        "symbol": "SOL/USDT",
        "num_ticks": 30,
        "base_spread_bps": 12.0,
    }

    response = client.post("/api/v1/market-making/simulate", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["total_ticks"] == 30
    assert "net_pnl" in data
    assert "sharpe_ratio" in data


def test_api_adr_arbitrage_endpoint():
    client = TestClient(test_app)
    payload = {
        "local_symbol": "PETR4",
        "adr_symbol": "PBR",
        "local_price": "35.00",
        "adr_price": "72.00",
        "conversion_ratio": "2.0",
    }

    response = client.post("/api/v1/market-making/adr-arbitrage", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["action"] == "SELL_ADR_BUY_LOCAL"
    assert data["net_profit_bps"] > 0
