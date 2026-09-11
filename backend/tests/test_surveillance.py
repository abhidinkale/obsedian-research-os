from __future__ import annotations
import uuid
import pytest
from decimal import Decimal
from datetime import datetime, timezone
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.schemas.market import MarketType
from app.schemas.market_data import Timeframe
from app.schemas.thesis import (
    InvestmentThesisCreate,
    ThesisStatus,
    ThesisDirection,
)
from app.schemas.portfolio import PortfolioCreate
from app.schemas.surveillance import AlertSeverity, AlertCategory
from app.models.thesis import InvestmentThesis
from app.models.ledger import DecisionLedgerEntry
from app.engines.thesis.service import thesis_service
from app.engines.portfolio.service import portfolio_service
from app.engines.surveillance.watchdog import FalsificationWatchdog
from app.engines.surveillance.orchestrator import SurveillanceOrchestrator, surveillance_orchestrator


# ------------------------------------------------------------------------------
# 1. Falsification Watchdog Unit Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_watchdog_detects_price_floor_breach(direct_db_session: AsyncSession):
    """Verifies that the watchdog automatically detects a price support breach and invalidates the thesis."""
    watchdog = FalsificationWatchdog()
    now_utc = datetime.now(timezone.utc)

    # 1. Create Bullish thesis with $80,000 support level
    thesis = await thesis_service.create_thesis(
        direct_db_session,
        InvestmentThesisCreate(
            symbol="BTC/USDT",
            market_type=MarketType.CRYPTO,
            title="BTC Bullish Trend Continuation",
            direction=ThesisDirection.BULLISH,
            target_horizon_days=90,
            summary="Testing price floor falsification",
            falsification_criteria="Loss of 50-day moving average support below $80,000.",
        ),
    )
    assert thesis.status == ThesisStatus.ACTIVE.value

    # 2. Case A: Price is $85,000 (Above support) -> Should NOT breach
    inv_a, alerts_a = await watchdog.evaluate_active_theses(
        direct_db_session,
        current_prices={"BTC/USDT": Decimal("85000.00")},
    )
    assert len(inv_a) == 0
    assert len(alerts_a) == 0

    # 3. Case B: Price drops to $78,000 (Below $80,000 support) -> MUST breach & invalidate
    inv_b, alerts_b = await watchdog.evaluate_active_theses(
        direct_db_session,
        current_prices={"BTC/USDT": Decimal("78000.00")},
    )
    assert len(inv_b) == 1
    assert inv_b[0].id == thesis.id
    assert inv_b[0].status == ThesisStatus.INVALIDATED.value
    assert "below critical falsification threshold" in inv_b[0].invalidation_reason
    assert len(alerts_b) == 1
    assert alerts_b[0].category == AlertCategory.FALSIFICATION

    # 4. Verify Decision Ledger entry
    stmt = select(DecisionLedgerEntry).where(DecisionLedgerEntry.symbol == "BTC/USDT")
    ledger_entries = list((await direct_db_session.execute(stmt)).scalars().all())
    assert len(ledger_entries) >= 1
    latest_entry = ledger_entries[-1]
    assert latest_entry.action == "THESIS_INVALIDATED"
    assert latest_entry.actor == "FALSIFICATION_WATCHDOG"
    assert latest_entry.status == "EXECUTED"


@pytest.mark.asyncio
async def test_watchdog_detects_conviction_decay(direct_db_session: AsyncSession):
    """Verifies that watchdog invalidates a thesis if conviction deteriorates below 35%."""
    watchdog = FalsificationWatchdog()

    thesis = await thesis_service.create_thesis(
        direct_db_session,
        InvestmentThesisCreate(
            symbol="ETH/USDT",
            market_type=MarketType.CRYPTO,
            title="ETH Trend Thesis",
            direction=ThesisDirection.BULLISH,
            target_horizon_days=90,
            summary="Testing conviction deterioration",
        ),
    )
    # Artificially decay conviction score
    thesis.conviction_score = 0.20
    await direct_db_session.commit()

    inv, alerts = await watchdog.evaluate_active_theses(
        direct_db_session,
        current_prices={"ETH/USDT": Decimal("3000.00")},
    )
    assert len(inv) == 1
    assert inv[0].id == thesis.id
    assert inv[0].status == ThesisStatus.INVALIDATED.value
    assert "conviction score deteriorated" in inv[0].invalidation_reason


# ------------------------------------------------------------------------------
# 2. Surveillance Orchestrator Cycle Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_surveillance_orchestrator_run_cycle(direct_db_session: AsyncSession):
    """Verifies that an on-demand surveillance cycle completes all 6 steps cleanly."""
    orchestrator = SurveillanceOrchestrator(default_universe=["BTC/USDT"])

    # Create portfolio to test rebalancing step
    port = await portfolio_service.create_portfolio(
        direct_db_session,
        PortfolioCreate(name="Surveillance Test Port", initial_cash=Decimal("100000.00")),
    )

    # Seed mock market price
    prices = {"BTC/USDT": Decimal("75000.00")}

    result = await orchestrator.run_cycle(
        db=direct_db_session,
        universe=["BTC/USDT"],
        market_prices=prices,
    )

    assert result.cycle_id is not None
    assert result.duration_ms >= 0.0
    assert result.universe == ["BTC/USDT"]
    assert orchestrator.total_cycles_completed >= 1
    assert orchestrator.last_cycle_status in ["SUCCESS", "DEGRADED"]


@pytest.mark.asyncio
async def test_surveillance_resilience_and_error_isolation(direct_db_session: AsyncSession):
    """Verifies that an error in one symbol is isolated and does not abort the cycle."""
    orchestrator = SurveillanceOrchestrator()

    # Pass an invalid/failing symbol alongside a valid one
    result = await orchestrator.run_cycle(
        db=direct_db_session,
        universe=["INVALID_TICKER_XYZ", "BTC/USDT"],
        market_prices={"BTC/USDT": Decimal("70000.00")},
    )

    # Cycle should complete successfully despite one asset failing
    assert result.cycle_id is not None
    # An alert should be emitted for the failing ticker
    assert any(a.symbol == "INVALID_TICKER_XYZ" for a in result.alerts)


# ------------------------------------------------------------------------------
# 3. Background Worker Loop Lifecycle Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_surveillance_worker_loop_start_and_stop():
    """Verifies starting and stopping the background loop."""
    orchestrator = SurveillanceOrchestrator()
    assert orchestrator.is_running is False

    orchestrator.start_loop(interval_seconds=10, universe=["BTC/USDT"])
    assert orchestrator.is_running is True
    assert orchestrator.interval_seconds == 10
    assert orchestrator.tracked_universe == ["BTC/USDT"]

    status = orchestrator.get_status()
    assert status.is_running is True
    assert status.interval_seconds == 10

    orchestrator.stop_loop()
    assert orchestrator.is_running is False


# ------------------------------------------------------------------------------
# 4. REST API Integration Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_surveillance_endpoints(async_client: AsyncClient):
    """Verifies surveillance REST endpoints: /run, /status, /start, /stop, /ledger."""
    # 1. Get Status
    status_res = await async_client.get("/api/v1/surveillance/status")
    assert status_res.status_code == 200
    st_data = status_res.json()
    assert "is_running" in st_data
    assert "interval_seconds" in st_data

    # 2. Run On-Demand Cycle
    run_res = await async_client.post("/api/v1/surveillance/run?universe=BTC/USDT")
    assert run_res.status_code == 200
    cycle_data = run_res.json()
    assert "cycle_id" in cycle_data
    assert "duration_ms" in cycle_data
    assert cycle_data["universe"] == ["BTC/USDT"]

    # 3. Start Background Worker
    start_payload = {"interval_seconds": 30, "universe": ["BTC/USDT", "ETH/USDT"]}
    start_res = await async_client.post("/api/v1/surveillance/start", json=start_payload)
    assert start_res.status_code == 200
    assert start_res.json()["is_running"] is True
    assert start_res.json()["interval_seconds"] == 30

    # 4. Stop Background Worker
    stop_res = await async_client.post("/api/v1/surveillance/stop")
    assert stop_res.status_code == 200
    assert stop_res.json()["is_running"] is False

    # 5. Query Decision Ledger
    ledger_res = await async_client.get("/api/v1/surveillance/ledger")
    assert ledger_res.status_code == 200
    assert isinstance(ledger_res.json(), list)
