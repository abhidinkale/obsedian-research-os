#!/usr/bin/env python3
from __future__ import annotations
"""
OBSEDIAN - Milestone 4.3: Investment Thesis Engine Demonstration

Demonstrates the complete end-to-end intelligence synthesis pipeline:
REAL BINANCE BTC/USDT DATA
       ↓
M4.1 QUANT FACTOR SIGNALS
       ↓
M4.2 CANONICAL RESEARCH EVIDENCE
       ↓
DATABASE PERSISTENCE & DEDUPLICATION
       ↓
M4.3 INVESTMENT THESIS SYNTHESIS
       ↓
RELATIONAL EVIDENCE LINKAGE (Bull Case vs Bear Case)
       ↓
MATHEMATICAL CONVICTION SCORING
       ↓
FALSIFICATION CRITERIA & LIFECYCLE AUDIT
"""

import asyncio
import logging
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

# Suppress verbose dependency logging
logging.getLogger("aiosqlite").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import settings
from app.models.base import Base
from app.schemas.market import MarketType
from app.schemas.market_data import Timeframe
from app.schemas.thesis import (
    InvestmentThesisSynthesizeRequest,
    ThesisStatus,
)
from app.engines.market_data.providers.crypto import BinanceCryptoMarketDataProvider
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.engine import MarketDataEngine
from app.engines.quant.engine import quant_engine
from app.engines.research.evidence_service import evidence_service
from app.engines.research.quant_bridge import signal_batch_to_evidence_list
from app.engines.thesis.service import thesis_service


async def main():
    print("=" * 88)
    print("  OBSEDIAN MILESTONE 4.3 - INVESTMENT THESIS ENGINE DEMONSTRATION")
    print("=" * 88)

    # 1. Database Connection Setup
    db_url = settings.DATABASE_URL
    try:
        engine = create_async_engine(db_url, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print(f"\n[1/6] Connected to Database: {db_url.split('@')[-1]}")
    except Exception as e:
        print(f"\n[1/6] PostgreSQL not reachable ({e}). Using persistent SQLite fallback.")
        db_url = "sqlite+aiosqlite:///obsedian_thesis_demo.db"
        engine = create_async_engine(db_url, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print(f"      Initialized SQLite DB: obsedian_thesis_demo.db")

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    # 2. Ingest Real Market Data from Binance
    MarketDataProviderRegistry.initialize()
    MarketDataProviderRegistry.register_provider(
        provider=BinanceCryptoMarketDataProvider(),
        as_default_for=[MarketType.CRYPTO],
    )
    md_engine = MarketDataEngine()

    symbol = "BTC/USDT"
    print(f"\n[2/6] Ingesting real daily bars for {symbol} from Binance API...")
    try:
        bars = await md_engine.get_historical_bars(
            symbol=symbol,
            market_type=MarketType.CRYPTO,
            timeframe=Timeframe.D1,
            limit=90,
        )
        print(f"      Successfully fetched {len(bars)} daily bars.")
        print(f"      Period: {bars[0].timestamp.strftime('%Y-%m-%d')} to {bars[-1].timestamp.strftime('%Y-%m-%d')}")
        print(f"      Latest Close Price: ${bars[-1].close:,.2f} at {bars[-1].timestamp.strftime('%Y-%m-%d %H:%M UTC')}")
    except Exception as e:
        print(f"      Error fetching real data from Binance: {e}")
        return

    # 3. Compute M4.1 Quant Signals & Convert to M4.2 Research Evidence
    print(f"\n[3/6] Computing M4.1 Quant Signals & Ingesting M4.2 Research Evidence...")
    batch = quant_engine.compute_signals(symbol=symbol, bars=bars)
    now_utc = datetime.now(timezone.utc)
    evidence_items = signal_batch_to_evidence_list(
        batch=batch,
        market_type=MarketType.CRYPTO,
        include_composite=True,
        ingestion_time=now_utc,
    )

    async with session_factory() as session:
        stored_ev, created_cnt, dedup_cnt = await evidence_service.store_evidence_batch(
            db=session, items=evidence_items
        )
        print(f"      Persisted {created_cnt} new evidence records (Deduplicated: {dedup_cnt}).")

    # 4. Synthesize Investment Thesis (M4.3)
    print(f"\n[4/6] Synthesizing M4.3 Investment Thesis for {symbol}...")
    async with session_factory() as session:
        synth_req = InvestmentThesisSynthesizeRequest(
            symbol=symbol,
            market_type=MarketType.CRYPTO,
            target_horizon_days=90,
        )
        thesis_orm = await thesis_service.synthesize_thesis_from_evidence(session, synth_req)
        thesis = thesis_service.to_read_schema(thesis_orm)

        print("\n" + "-" * 88)
        print(f"THESIS TITLE:     {thesis.title}")
        print(f"SYMBOL / MARKET:  {thesis.symbol} ({thesis.market_type.value})")
        print(f"DIRECTION:        {thesis.direction.value}")
        print(f"STATUS:           {thesis.status.value}")
        print(f"HORIZON:          {thesis.target_horizon_days} Days")
        print(f"CONVICTION SCORE: {thesis.conviction_score * 100:.1f}%")
        print("-" * 88)
        print(f"EXECUTIVE SUMMARY:\n{thesis.summary}")
        print("-" * 88)

        print(f"\n[5/6] Structured Bull/Bear Arguments & Linked Evidence Provenance:")
        print(f"      Evidence Breakdown: {thesis.supporting_evidence_count} Supporting | "
              f"{thesis.contradicting_evidence_count} Contradicting | {thesis.neutral_evidence_count} Neutral")

        for idx, arg in enumerate(thesis.arguments, 1):
            stance_tag = f"[{arg.stance}]"
            print(f"\n      Argument {idx} {stance_tag} (Source: {arg.agent_source}, Conf: {arg.confidence_score:.2f}):")
            for line in arg.content.split("\n"):
                print(f"        {line}")

        print("\n      Linked Evidence Audit Ledger:")
        print(f"      {'ROLE':<14} | {'TYPE':<14} | {'WEIGHT':<6} | {'SOURCE':<24} | TITLE")
        print("      " + "-" * 80)
        for link in thesis.evidence_links:
            title_trunc = (link.evidence_title or "N/A")[:30]
            print(f"      {link.role.value:<14} | {(link.evidence_type or 'N/A'):<14} | "
                  f"{link.weight:<6.1f} | {(link.evidence_source or 'N/A'):<24} | {title_trunc}")

        print("\n      FALSIFICATION CRITERIA:")
        for line in (thesis.falsification_criteria or "").split("\n"):
            print(f"        {line}")

    # 5. Lifecycle State Transitions Audit
    print(f"\n[6/6] Auditing State Machine Lifecycle & Invalidation Tracking...")
    async with session_factory() as session:
        # Test invalidation
        inv_reason = "Loss of 50-day moving average support ($76,028) invalidated trend hypothesis."
        updated_inv = await thesis_service.update_thesis_status(
            session,
            thesis_id=thesis.id,
            new_status=ThesisStatus.INVALIDATED,
            reason=inv_reason,
        )
        assert updated_inv.status == "INVALIDATED"
        assert updated_inv.invalidation_reason == inv_reason
        assert updated_inv.invalidated_at is not None
        print(f"      [PASS] Status Transition: ACTIVE -> INVALIDATED (Audited: '{inv_reason}')")

        # Reactivate
        reactivated = await thesis_service.update_thesis_status(
            session,
            thesis_id=thesis.id,
            new_status=ThesisStatus.ACTIVE,
        )
        assert reactivated.status == "ACTIVE"
        assert reactivated.invalidated_at is None
        print(f"      [PASS] Status Transition: INVALIDATED -> ACTIVE (Reset verified)")

    print("\n" + "=" * 88)
    print("  OBSEDIAN MILESTONE 4.3: INVESTMENT THESIS ENGINE VERIFIED SUCCESSFULLY")
    print("=" * 88 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
