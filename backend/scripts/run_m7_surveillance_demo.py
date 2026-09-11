#!/usr/bin/env python3
from __future__ import annotations
"""
OBSEDIAN - Milestone 7: Autonomous Surveillance & Orchestration Engine Demonstration

Demonstrates the complete continuous autonomous loop operating on real Binance market data:
1. REAL BINANCE MARKET DATA SYNC
       ↓
2. QUANT FACTOR SIGNALS & RESEARCH EVIDENCE INGESTION
       ↓
3. AUTOMATED FALSIFICATION WATCHDOG (Criteria breach detection & atomic invalidation)
       ↓
4. MULTI-AGENT INVESTMENT DEBATE SURVEILLANCE & ADJUDICATION
       ↓
5. RISK ENGINE PORTFOLIO ALLOCATION & AUTONOMOUS REBALANCING
       ↓
6. PAPER TRADING EXECUTION (Live market quotes, fees, slippage, atomic ledger fills)
       ↓
7. IMMUTABLE DECISION LEDGER & SYSTEM HEALTH AUDIT
"""

import asyncio
import logging
import os
import sys
import uuid
from decimal import Decimal
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select, desc

# Suppress verbose dependency logging
logging.getLogger("aiosqlite").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import settings
from app.models.base import Base
from app.models.ledger import DecisionLedgerEntry
from app.models.debate import InvestmentDebate
from app.models.thesis import InvestmentThesis
from app.schemas.market import MarketType
from app.schemas.market_data import Timeframe
from app.schemas.thesis import (
    InvestmentThesisCreate,
    ThesisStatus,
    ThesisDirection,
)
from app.schemas.debate import RecommendationState
from app.schemas.portfolio import PortfolioCreate
from app.schemas.surveillance import AlertSeverity, AlertCategory
from app.engines.market_data.providers.crypto import BinanceCryptoMarketDataProvider
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.engine import MarketDataEngine
from app.engines.thesis.service import thesis_service
from app.engines.portfolio.service import portfolio_service
from app.engines.surveillance.orchestrator import surveillance_orchestrator


async def main():
    print("=" * 100)
    print("  OBSEDIAN MILESTONE 7: AUTONOMOUS SURVEILLANCE & ORCHESTRATION DEMONSTRATION")
    print("=" * 100)

    # 1. Database Connection Setup
    db_url = settings.DATABASE_URL
    try:
        engine = create_async_engine(db_url, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print(f"\n[1/7] Connected to Database: {db_url.split('@')[-1]}")
    except Exception as e:
        print(f"\n[1/7] Primary DB not reachable ({e}). Using persistent SQLite fallback.")
        db_url = "sqlite+aiosqlite:///obsedian_m7_demo.db"
        engine = create_async_engine(db_url, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print(f"      Initialized SQLite DB: obsedian_m7_demo.db")

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    surveillance_orchestrator.configure_session_factory(session_factory)

    # 2. Ingest Real Market Data from Binance
    MarketDataProviderRegistry.initialize()
    MarketDataProviderRegistry.register_provider(
        provider=BinanceCryptoMarketDataProvider(),
        as_default_for=[MarketType.CRYPTO],
    )
    md_engine = MarketDataEngine()

    universe = ["BTC/USDT", "ETH/USDT"]
    print(f"\n[2/7] Probing Live Market Data for Monitored Universe: {universe}")
    quotes = {}
    for sym in universe:
        try:
            q = await md_engine.get_latest_quote(sym, MarketType.CRYPTO)
            quotes[sym] = q.last_price
            print(f"      {sym:<10} Latest Live Quote: ${q.last_price:,.2f} at {q.timestamp.strftime('%Y-%m-%d %H:%M UTC')}")
        except Exception as e:
            print(f"      [WARNING] Could not fetch live quote for {sym}: {e}")
            quotes[sym] = Decimal("80000.00") if "BTC" in sym else Decimal("2500.00")

    # 3. Seed Paper Portfolio Account
    print(f"\n[3/7] Initializing Portfolio Account...")
    async with session_factory() as session:
        port = await portfolio_service.create_portfolio(
            session,
            PortfolioCreate(
                name="OBSEDIAN 24/7 Autonomous Fund",
                description="Live surveillance-driven algorithmic portfolio",
                base_currency="USD",
                initial_cash=Decimal("100000.00"),
            ),
        )
        print(f"      Portfolio Name:    {port.name}")
        print(f"      Portfolio ID:      {port.id}")
        print(f"      Starting Cash:     ${port.initial_cash:,.2f}")

    # 4. Formulate Active Theses (One robust candidate, one with breached support level)
    print(f"\n[4/7] Formulating Active Theses for Surveillance...")
    now_utc = datetime.now(timezone.utc)
    async with session_factory() as session:
        # Thesis 1: BTC/USDT (Support at $65,000, current price ~$79,000 -> Should survive & qualify)
        t_btc = await thesis_service.create_thesis(
            session,
            InvestmentThesisCreate(
                symbol="BTC/USDT",
                market_type=MarketType.CRYPTO,
                title="BTC Structural Trend Continuation",
                direction=ThesisDirection.BULLISH,
                target_horizon_days=90,
                summary="Trend following thesis with key support well below market.",
                falsification_criteria="Loss of moving average support below $65,000.",
            ),
        )

        # Seed candidate debate for BTC
        deb_btc = InvestmentDebate(
            id=uuid.uuid4(),
            thesis_id=t_btc.id,
            symbol="BTC/USDT",
            decision_timestamp=now_utc,
            evidence_snapshot_hash="btc_hash_m7",
            evidence_snapshot=[],
            bull_output={"core_argument": "Multi-month trend alignment", "confidence": 0.85, "expected_path": "Expansion"},
            bear_output={"core_argument": "Overbought oscillation", "confidence": 0.30, "expected_failure_path": "Consolidation"},
            judge_output={
                "final_direction": "BULLISH",
                "conviction_score": 0.80,
                "strongest_bull_argument": "Trend continuation",
                "strongest_bear_argument": "Overbought momentum",
                "recommendation_state": RecommendationState.CANDIDATE.value,
                "synthesis_rationale": "Bullish trend convergence decisive.",
                "evidence_sufficiency_assessment": "Sufficient",
            },
            final_direction=ThesisDirection.BULLISH.value,
            conviction_score=0.80,
            recommendation_state=RecommendationState.CANDIDATE.value,
            model_provider="MOCK",
            model_name="mock",
        )
        session.add(deb_btc)

        # Thesis 2: ETH/USDT (Support set artificially high at $5,000 -> current price ~$2,000-$3,000 will breach!)
        t_eth = await thesis_service.create_thesis(
            session,
            InvestmentThesisCreate(
                symbol="ETH/USDT",
                market_type=MarketType.CRYPTO,
                title="ETH Aggressive Breakout Hypothesis",
                direction=ThesisDirection.BULLISH,
                target_horizon_days=30,
                summary="Aggressive setup requiring sustained momentum above $5,000.",
                falsification_criteria="Loss of technical support below $5,000.",
            ),
        )
        await session.commit()

        print(f"      [1] {t_btc.symbol} Setup: Falsification Support = $65,000  (Live Price: ${quotes.get('BTC/USDT', Decimal('0')):,.2f}) -> EXPECT: SURVIVE")
        print(f"      [2] {t_eth.symbol} Setup: Falsification Support = $5,000   (Live Price: ${quotes.get('ETH/USDT', Decimal('0')):,.2f}) -> EXPECT: INVALIDATE")

    # 5. Execute Autonomous Surveillance Cycle
    print(f"\n[5/7] Executing Autonomous Surveillance Cycle via SurveillanceOrchestrator...")
    async with session_factory() as session:
        cycle_result = await surveillance_orchestrator.run_cycle(
            db=session,
            universe=universe,
            market_prices=quotes,
        )

        print(f"\n      CYCLE OUTCOME ({cycle_result.duration_ms:.1f}ms):")
        print(f"      - Cycle ID:              {cycle_result.cycle_id}")
        print(f"      - Historical Bars Poll:  {cycle_result.bars_ingested} bars")
        print(f"      - Research Evidence Add: {cycle_result.evidence_created} new items")
        print(f"      - Theses Evaluated:      {cycle_result.theses_evaluated} active")
        print(f"      - Theses Invalidated:    {cycle_result.theses_invalidated} breached")
        print(f"      - Autonomous Fills:      {cycle_result.trades_executed} executed")

        print("\n      Emitted Surveillance Alerts:")
        for a in cycle_result.alerts:
            print(f"      [{a.severity.value}] [{a.category.value}] {a.message}")

    # 6. Verify Updated Thesis Lifecycle & Portfolio Execution
    print(f"\n[6/7] Auditing Post-Cycle System State...")
    async with session_factory() as session:
        # Check ETH thesis status
        stmt_eth = select(InvestmentThesis).where(InvestmentThesis.id == t_eth.id)
        updated_eth = (await session.execute(stmt_eth)).scalars().first()
        assert updated_eth.status == ThesisStatus.INVALIDATED.value
        print(f"      [VERIFIED] ETH/USDT Thesis Status: {updated_eth.status}")
        print(f"                 Invalidation Reason:    {updated_eth.invalidation_reason}")

        # Check BTC thesis status
        stmt_btc = select(InvestmentThesis).where(InvestmentThesis.id == t_btc.id)
        updated_btc = (await session.execute(stmt_btc)).scalars().first()
        assert updated_btc.status == ThesisStatus.ACTIVE.value
        print(f"      [VERIFIED] BTC/USDT Thesis Status: {updated_btc.status} (Maintained)")

        # Check Portfolio Holdings
        port_updated = await portfolio_service.get_portfolio_by_id(session, port.id)
        port_read = portfolio_service.to_read_schema(port_updated, current_prices=quotes)
        print(f"\n      Updated Portfolio State:")
        print(f"      - Cash Balance:        ${port_read.cash_balance:,.2f}")
        print(f"      - Total Equity (NAV):  ${port_read.total_equity:,.2f}")
        print(f"      - Open Positions:      {len(port_read.positions)}")
        for p in port_read.positions:
            print(f"        * {p.symbol}: {p.quantity:.6f} units @ avg entry ${p.average_entry_price:,.2f} (Value: ${p.market_value:,.2f})")

    # 7. Audit Decision Ledger
    print(f"\n[7/7] Auditing Immutable Decision Ledger...")
    async with session_factory() as session:
        stmt_ledger = select(DecisionLedgerEntry).order_by(desc(DecisionLedgerEntry.created_at)).limit(10)
        entries = list((await session.execute(stmt_ledger)).scalars().all())

        print(f"      Recent Decision Ledger Audit Entries ({len(entries)} logged):")
        print(f"      {'ACTION':<24} | {'ACTOR':<25} | {'SYMBOL':<10} | {'STATUS':<10} | REASONING")
        print("      " + "-" * 95)
        for e in entries:
            reason_trunc = (e.reasoning or "")[:40]
            print(f"      {e.action:<24} | {e.actor:<25} | {(e.symbol or 'N/A'):<10} | {e.status:<10} | {reason_trunc}...")

    print("\n" + "=" * 100)
    print("  OBSEDIAN MILESTONE 7: AUTONOMOUS SURVEILLANCE & ORCHESTRATION VERIFIED")
    print("=" * 100 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
