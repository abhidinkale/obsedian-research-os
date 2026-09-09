from __future__ import annotations
import uuid
import pytest
from decimal import Decimal
from datetime import datetime, timezone
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.market import MarketType, OrderSide, OrderType
from app.schemas.thesis import (
    InvestmentThesisCreate,
    InvestmentThesisRead,
    ThesisStatus,
    ThesisDirection,
)
from app.schemas.debate import RecommendationState
from app.schemas.risk import RiskParameters, PaperOrderPlan
from app.schemas.portfolio import PortfolioCreate
from app.models.portfolio import PaperPortfolio, PaperPosition
from app.models.debate import InvestmentDebate
from app.engines.risk.engine import RiskEngine
from app.engines.portfolio.construction import PortfolioConstructionEngine
from app.engines.portfolio.execution import PaperTradingExecutionEngine
from app.engines.portfolio.service import portfolio_service
from app.engines.thesis.service import thesis_service


# ------------------------------------------------------------------------------
# 1. Risk Engine Unit Tests
# ------------------------------------------------------------------------------

def test_risk_engine_single_position_cap_and_conviction_sizing():
    """Verifies that conviction scales allocation and concentration cap clips it."""
    params = RiskParameters(
        max_single_position_pct=0.25,
        max_gross_exposure_pct=0.90,
        min_cash_reserve_pct=0.10,
    )
    engine = RiskEngine(params)

    # 1. Thesis with 50% conviction: raw = 0.25 * 0.50 = 0.125 (12.5%)
    now_utc = datetime.now(timezone.utc)
    t1 = InvestmentThesisRead(
        id=uuid.uuid4(),
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        direction=ThesisDirection.BULLISH,
        status=ThesisStatus.ACTIVE,
        target_horizon_days=90,
        title="Test BTC",
        summary="Test",
        conviction_score=0.50,
        created_at=now_utc,
    )

    allocs, cash_w, cash_val, summary = engine.compute_allocations(
        candidate_theses=[(t1, 0.30)],  # vol 30% <= target 40%
        total_equity=Decimal("100000.00"),
        high_water_mark=Decimal("100000.00"),
    )

    assert len(allocs) == 1
    assert allocs[0].target_weight == 0.125
    assert allocs[0].target_value == Decimal("12500.00")
    assert cash_w == 0.875
    assert cash_val == Decimal("87500.00")

    # 2. Thesis with 100% conviction: raw = 0.25 * 1.0 = 0.25 (capped at max single pos)
    t2 = InvestmentThesisRead(
        id=uuid.uuid4(),
        symbol="ETH/USDT",
        market_type=MarketType.CRYPTO,
        direction=ThesisDirection.BULLISH,
        status=ThesisStatus.ACTIVE,
        target_horizon_days=90,
        title="Test ETH",
        summary="Test",
        conviction_score=1.00,
        created_at=now_utc,
    )

    allocs_max, _, _, _ = engine.compute_allocations(
        candidate_theses=[(t2, 0.30)],
        total_equity=Decimal("100000.00"),
        high_water_mark=Decimal("100000.00"),
    )
    assert allocs_max[0].target_weight == 0.25
    assert allocs_max[0].target_value == Decimal("25000.00")


def test_risk_engine_volatility_scaling():
    """Verifies that high-volatility assets are scaled down inversely."""
    params = RiskParameters(
        max_single_position_pct=0.25,
        target_volatility_annualized=0.40,  # 40% target
    )
    engine = RiskEngine(params)
    now_utc = datetime.now(timezone.utc)

    t = InvestmentThesisRead(
        id=uuid.uuid4(),
        symbol="SOL/USDT",
        market_type=MarketType.CRYPTO,
        direction=ThesisDirection.BULLISH,
        status=ThesisStatus.ACTIVE,
        target_horizon_days=90,
        title="High Vol Asset",
        summary="Test",
        conviction_score=1.00,
        created_at=now_utc,
    )

    # Asset vol is 80% (double target vol 40%) -> scalar = 0.50
    # Expected target weight = 0.25 * 0.50 = 0.125
    allocs, _, _, _ = engine.compute_allocations(
        candidate_theses=[(t, 0.80)],
        total_equity=Decimal("100000.00"),
        high_water_mark=Decimal("100000.00"),
    )
    assert allocs[0].target_weight == 0.125
    assert any("Volatility scaling applied" in n for n in allocs[0].risk_notes)


def test_risk_engine_drawdown_circuit_breaker():
    """Verifies that trailing drawdown >= 15% activates circuit breaker and derisks by 50%."""
    params = RiskParameters(
        max_single_position_pct=0.25,
        max_portfolio_drawdown_pct=0.15,
    )
    engine = RiskEngine(params)
    now_utc = datetime.now(timezone.utc)

    t = InvestmentThesisRead(
        id=uuid.uuid4(),
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        direction=ThesisDirection.BULLISH,
        status=ThesisStatus.ACTIVE,
        target_horizon_days=90,
        title="Test BTC",
        summary="Test",
        conviction_score=1.00,
        created_at=now_utc,
    )

    # HWM is $100,000, current equity is $80,000 -> Drawdown = 20% >= 15% limit
    allocs, cash_w, _, summary = engine.compute_allocations(
        candidate_theses=[(t, 0.30)],
        total_equity=Decimal("80000.00"),
        high_water_mark=Decimal("100000.00"),
    )

    assert summary["circuit_breaker_active"] is True
    assert summary["current_drawdown_pct"] == 0.20
    # 0.25 halved to 0.125
    assert allocs[0].target_weight == 0.125
    assert any("Circuit breaker active" in n for n in allocs[0].risk_notes)


def test_risk_engine_gross_exposure_and_cash_floor():
    """Verifies that multiple positions are scaled pro-rata to preserve minimum cash reserve."""
    params = RiskParameters(
        max_single_position_pct=0.30,
        max_gross_exposure_pct=0.80,  # max 80% gross exposure
        min_cash_reserve_pct=0.20,    # min 20% cash reserve
    )
    engine = RiskEngine(params)
    now_utc = datetime.now(timezone.utc)

    # 4 assets with 100% conviction -> unconstrained sum = 4 * 0.30 = 1.20 (120%)
    theses = []
    for s in ["BTC/USDT", "ETH/USDT", "SOL/USDT", "AVAX/USDT"]:
        theses.append(
            (
                InvestmentThesisRead(
                    id=uuid.uuid4(),
                    symbol=s,
                    market_type=MarketType.CRYPTO,
                    direction=ThesisDirection.BULLISH,
                    status=ThesisStatus.ACTIVE,
                    target_horizon_days=90,
                    title=f"Test {s}",
                    summary="Test",
                    conviction_score=1.00,
                    created_at=now_utc,
                ),
                0.30,
            )
        )

    allocs, cash_w, cash_val, summary = engine.compute_allocations(
        candidate_theses=theses,
        total_equity=Decimal("100000.00"),
        high_water_mark=Decimal("100000.00"),
    )

    total_long_w = sum(a.target_weight for a in allocs)
    assert total_long_w <= 0.80
    assert cash_w >= 0.20
    assert cash_val >= Decimal("20000.00")
    for a in allocs:
        assert a.target_weight == 0.20  # 0.80 / 4


# ------------------------------------------------------------------------------
# 2. Portfolio Construction & Rebalance Delta Planner Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_portfolio_construction_rebalance_delta_planning(direct_db_session: AsyncSession):
    """Verifies rebalancing delta math: BUY new target, TRIM overweight, SELL liquidated holding."""
    p = await portfolio_service.create_portfolio(
        direct_db_session,
        PortfolioCreate(name="Delta Test Portfolio", initial_cash=Decimal("100000.00")),
    )

    # Seed existing positions:
    # 1. BTC holding: 1.0 BTC @ $70,000 = $70,000 (currently 70% of equity)
    # 2. OLD holding: 1000 OLD @ $10 = $10,000 (to be liquidated)
    p.cash_balance = Decimal("20000.00")
    pos_btc = PaperPosition(
        portfolio_id=p.id,
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO.value,
        quantity=Decimal("1.0"),
        average_entry_price=Decimal("65000.00"),
        current_price=Decimal("70000.00"),
    )
    pos_old = PaperPosition(
        portfolio_id=p.id,
        symbol="OLD/USDT",
        market_type=MarketType.CRYPTO.value,
        quantity=Decimal("1000.0"),
        average_entry_price=Decimal("10.00"),
        current_price=Decimal("10.00"),
    )
    direct_db_session.add(pos_btc)
    direct_db_session.add(pos_old)
    p.positions.append(pos_btc)
    p.positions.append(pos_old)
    await direct_db_session.commit()

    # Total equity = $20,000 cash + $70,000 BTC + $10,000 OLD = $100,000
    now_utc = datetime.now(timezone.utc)
    # Target: BTC target weight 25% ($25,000) -> TRIM from $70,000 to $25,000
    #         ETH target weight 25% ($25,000) -> BUY new from $0 to $25,000
    #         OLD holding has no thesis -> SELL entire 1000 units
    t_btc = InvestmentThesisRead(
        id=uuid.uuid4(),
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        direction=ThesisDirection.BULLISH,
        status=ThesisStatus.ACTIVE,
        target_horizon_days=90,
        title="BTC Candidate",
        summary="Test",
        conviction_score=1.00,
        created_at=now_utc,
    )
    t_eth = InvestmentThesisRead(
        id=uuid.uuid4(),
        symbol="ETH/USDT",
        market_type=MarketType.CRYPTO,
        direction=ThesisDirection.BULLISH,
        status=ThesisStatus.ACTIVE,
        target_horizon_days=90,
        title="ETH Candidate",
        summary="Test",
        conviction_score=1.00,
        created_at=now_utc,
    )

    engine = PortfolioConstructionEngine(risk_engine=RiskEngine(RiskParameters(max_single_position_pct=0.25)))
    prices = {
        "BTC/USDT": Decimal("70000.00"),
        "ETH/USDT": Decimal("3500.00"),
        "OLD/USDT": Decimal("10.00"),
    }

    plan = await engine.generate_target_plan(
        db=direct_db_session,
        portfolio_id=p.id,
        override_candidates=[(t_btc, 0.30), (t_eth, 0.30)],
        market_prices=prices,
    )

    assert plan.total_equity == Decimal("100000.00")
    orders_by_symbol = {o.symbol: o for o in plan.rebalance_orders}

    # 1. OLD/USDT must be liquidated
    assert "OLD/USDT" in orders_by_symbol
    assert orders_by_symbol["OLD/USDT"].side == OrderSide.SELL
    assert orders_by_symbol["OLD/USDT"].quantity == Decimal("1000.0")

    # 2. BTC/USDT must be trimmed ($70,000 -> $25,000 delta = -$45,000)
    assert "BTC/USDT" in orders_by_symbol
    assert orders_by_symbol["BTC/USDT"].side == OrderSide.SELL
    assert orders_by_symbol["BTC/USDT"].estimated_value == Decimal("45000.00")

    # 3. ETH/USDT must be bought ($0 -> $25,000)
    assert "ETH/USDT" in orders_by_symbol
    assert orders_by_symbol["ETH/USDT"].side == OrderSide.BUY
    assert orders_by_symbol["ETH/USDT"].estimated_value == Decimal("25000.00")


# ------------------------------------------------------------------------------
# 3. Paper Trading Execution Engine Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_paper_trading_execution_buy_sell_accounting(direct_db_session: AsyncSession):
    """Verifies atomic paper execution: fee deduction, slippage, cash accounting, position creation, trade ledger."""
    p = await portfolio_service.create_portfolio(
        direct_db_session,
        PortfolioCreate(name="Exec Test Portfolio", initial_cash=Decimal("100000.00")),
    )

    exec_engine = PaperTradingExecutionEngine(fee_rate=0.001, slippage_bps=0.0)  # 0.1% fee, 0 slippage for exact math

    # 1. Execute BUY: 1.0 BTC @ $60,000
    buy_order = PaperOrderPlan(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=Decimal("1.0"),
        estimated_price=Decimal("60000.00"),
        estimated_value=Decimal("60000.00"),
        reason="Initial test allocation",
    )

    trades = await exec_engine.execute_order_plan(
        db=direct_db_session,
        portfolio_id=p.id,
        orders=[buy_order],
        execution_prices={"BTC/USDT": Decimal("60000.00")},
    )

    assert len(trades) == 1
    t_buy = trades[0]
    assert t_buy.side == OrderSide.BUY
    assert t_buy.quantity == Decimal("1.0")
    assert t_buy.price == Decimal("60000.00")
    assert t_buy.fee == Decimal("60.00")  # 0.1% of $60,000
    assert t_buy.total_cost == Decimal("60060.00")

    # Cash balance should be $100,000 - $60,060 = $39,940
    await direct_db_session.refresh(p)
    assert p.cash_balance == Decimal("39940.00")
    assert len(p.positions) == 1
    assert p.positions[0].symbol == "BTC/USDT"
    assert p.positions[0].quantity == Decimal("1.0")
    assert p.positions[0].average_entry_price == Decimal("60000.00")

    # 2. Execute SELL: 1.0 BTC @ $70,000 (profit)
    sell_order = PaperOrderPlan(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        side=OrderSide.SELL,
        order_type=OrderType.MARKET,
        quantity=Decimal("1.0"),
        estimated_price=Decimal("70000.00"),
        estimated_value=Decimal("70000.00"),
        reason="Profit taking",
    )

    trades_sell = await exec_engine.execute_order_plan(
        db=direct_db_session,
        portfolio_id=p.id,
        orders=[sell_order],
        execution_prices={"BTC/USDT": Decimal("70000.00")},
    )

    assert len(trades_sell) == 1
    t_sell = trades_sell[0]
    assert t_sell.side == OrderSide.SELL
    assert t_sell.fee == Decimal("70.00")  # 0.1% of $70,000
    assert t_sell.total_cost == Decimal("69930.00")  # net proceeds = 70,000 - 70 = 69,930
    assert t_sell.realized_pnl == Decimal("9930.00")  # 69,930 - 60,000 = 9,930

    await direct_db_session.refresh(p)
    # New cash = $39,940 + $69,930 = $109,870
    assert p.cash_balance == Decimal("109870.00")
    assert len(p.positions) == 0  # fully closed


# ------------------------------------------------------------------------------
# 4. REST API Integration Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_portfolio_endpoints(async_client: AsyncClient):
    """Verifies REST API endpoints for portfolio creation, retrieval, planning, and rebalance execution."""
    # 1. Create Portfolio
    payload = {
        "name": "API Test Portfolio",
        "description": "Integration test portfolio",
        "base_currency": "USD",
        "initial_cash": 100000.0,
    }
    create_res = await async_client.post("/api/v1/portfolios", json=payload)
    assert create_res.status_code == 201
    port_data = create_res.json()
    p_id = port_data["id"]
    assert port_data["name"] == "API Test Portfolio"
    assert Decimal(str(port_data["cash_balance"])) == Decimal("100000.00")

    # 2. Get Portfolio by ID
    get_res = await async_client.get(f"/api/v1/portfolios/{p_id}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == p_id

    # 3. Generate Plan
    plan_res = await async_client.post(f"/api/v1/portfolios/{p_id}/plan")
    assert plan_res.status_code == 200
    plan_data = plan_res.json()
    assert "target_cash_weight" in plan_data
    assert "rebalance_orders" in plan_data
    assert "allocations" in plan_data

    # 4. Execute Rebalance
    reb_res = await async_client.post(f"/api/v1/portfolios/{p_id}/rebalance")
    assert reb_res.status_code == 200
    assert isinstance(reb_res.json(), list)

    # 5. List Trades
    trades_res = await async_client.get(f"/api/v1/portfolios/{p_id}/trades")
    assert trades_res.status_code == 200
    assert isinstance(trades_res.json(), list)


@pytest.mark.asyncio
async def test_candidate_gating_strictly_enforced(direct_db_session: AsyncSession):
    """Verifies that only theses with M5 Judge recommendation_state == 'CANDIDATE' are selected."""
    engine = PortfolioConstructionEngine()
    now_utc = datetime.now(timezone.utc)

    # 1. Create a thesis that resulted in NO_ACTION
    t_no_action = await thesis_service.create_thesis(
        direct_db_session,
        InvestmentThesisCreate(
            symbol="NOACT/USDT",
            market_type=MarketType.CRYPTO,
            title="No Action Thesis",
            summary="Test",
            direction=ThesisDirection.BULLISH,
            target_horizon_days=90,
        ),
    )
    # Persist debate with NO_ACTION
    deb_no_action = InvestmentDebate(
        id=uuid.uuid4(),
        thesis_id=t_no_action.id,
        symbol="NOACT/USDT",
        decision_timestamp=now_utc,
        evidence_snapshot_hash="hash1",
        evidence_snapshot=[],
        bull_output={"core_argument": "Up", "confidence": 0.5, "expected_path": "Up"},
        bear_output={"core_argument": "Down", "confidence": 0.8, "expected_failure_path": "Down"},
        judge_output={
            "final_direction": "BEARISH",
            "conviction_score": 0.2,
            "strongest_bull_argument": "Up",
            "strongest_bear_argument": "Down",
            "recommendation_state": RecommendationState.NO_ACTION.value,
            "synthesis_rationale": "High risk",
            "evidence_sufficiency_assessment": "Sufficient",
        },
        final_direction=ThesisDirection.BEARISH.value,
        conviction_score=0.2,
        recommendation_state=RecommendationState.NO_ACTION.value,
        model_provider="MOCK",
        model_name="mock",
    )
    direct_db_session.add(deb_no_action)

    # 2. Create a thesis that resulted in CANDIDATE
    t_candidate = await thesis_service.create_thesis(
        direct_db_session,
        InvestmentThesisCreate(
            symbol="CAND/USDT",
            market_type=MarketType.CRYPTO,
            title="Candidate Thesis",
            summary="Test",
            direction=ThesisDirection.BULLISH,
            target_horizon_days=90,
        ),
    )
    # Persist debate with CANDIDATE
    deb_candidate = InvestmentDebate(
        id=uuid.uuid4(),
        thesis_id=t_candidate.id,
        symbol="CAND/USDT",
        decision_timestamp=now_utc,
        evidence_snapshot_hash="hash2",
        evidence_snapshot=[],
        bull_output={"core_argument": "Up", "confidence": 0.9, "expected_path": "Up"},
        bear_output={"core_argument": "Down", "confidence": 0.2, "expected_failure_path": "Down"},
        judge_output={
            "final_direction": "BULLISH",
            "conviction_score": 0.85,
            "strongest_bull_argument": "Up",
            "strongest_bear_argument": "Down",
            "recommendation_state": RecommendationState.CANDIDATE.value,
            "synthesis_rationale": "Strong bull convergence",
            "evidence_sufficiency_assessment": "Sufficient",
        },
        final_direction=ThesisDirection.BULLISH.value,
        conviction_score=0.85,
        recommendation_state=RecommendationState.CANDIDATE.value,
        model_provider="MOCK",
        model_name="mock",
    )
    direct_db_session.add(deb_candidate)
    await direct_db_session.commit()

    # Query candidate theses
    candidates = await engine.get_latest_candidate_theses(direct_db_session)
    candidate_symbols = [c[0].symbol for c in candidates]

    # Strictly CAND/USDT must be selected; NOACT/USDT must be excluded!
    assert "CAND/USDT" in candidate_symbols
    assert "NOACT/USDT" not in candidate_symbols
