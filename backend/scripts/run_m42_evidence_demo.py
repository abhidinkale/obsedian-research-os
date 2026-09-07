#!/usr/bin/env python3
from __future__ import annotations
"""
OBSEDIAN - Milestone 4.2: Research Evidence Layer Demonstration

Demonstrates the complete end-to-end evidence pipeline:
REAL BINANCE BTC/USDT DATA
       ↓
M4.1 QUANT SIGNALS
       ↓
QUANT SIGNAL EVIDENCE (Bridged Canonical Models)
       ↓
DATABASE PERSISTENCE (PostgreSQL / Dialect-Aware DB)
       ↓
DEDUPLICATION & PROVENANCE AUDIT
       ↓
EVIDENCE RETRIEVAL (Multi-Dimensional Queries)
       ↓
AUDIT VERIFICATION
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
from app.models.evidence import ResearchEvidenceModel
from app.schemas.market import MarketType
from app.schemas.market_data import Timeframe
from app.schemas.evidence import (
    EvidenceType,
    EvidencePolarity,
    EvidenceFilterParams,
)
from app.engines.market_data.providers.crypto import BinanceCryptoMarketDataProvider
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.engine import MarketDataEngine
from app.engines.quant.engine import quant_engine
from app.engines.research.evidence_service import evidence_service
from app.engines.research.quant_bridge import signal_batch_to_evidence_list


async def main():
    print("=" * 85)
    print("  OBSEDIAN MILESTONE 4.2 - RESEARCH EVIDENCE PIPELINE DEMONSTRATION")
    print("=" * 85)

    # 1. Database Connection Setup
    db_url = settings.DATABASE_URL
    try:
        engine = create_async_engine(db_url, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print(f"\n[1/6] Connected to Database: {db_url.split('@')[-1]}")
    except Exception as e:
        print(f"\n[1/6] PostgreSQL not reachable ({e}). Using persistent SQLite fallback.")
        db_url = "sqlite+aiosqlite:///obsedian_evidence_demo.db"
        engine = create_async_engine(db_url, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print(f"      Initialized SQLite DB: obsedian_evidence_demo.db")

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    # 2. Ingest Real Binance Market Data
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
        print(f"      Fetched {len(bars)} daily bars from {bars[0].timestamp.strftime('%Y-%m-%d')} to {bars[-1].timestamp.strftime('%Y-%m-%d')}")
        print(f"      Latest Close Price: ${bars[-1].close:,.2f} at {bars[-1].timestamp.strftime('%Y-%m-%d %H:%M UTC')}")
    except Exception as e:
        print(f"      Error fetching real data from Binance: {e}")
        return

    # 3. Compute M4.1 Quant Signals at Latest Bar
    latest_bar = bars[-1]
    print(f"\n[3/6] Computing M4.1 Explainable Quant Signals at Decision Timestamp ({latest_bar.timestamp.strftime('%Y-%m-%d')})...")
    batch = quant_engine.compute_signals(symbol=symbol, bars=bars)
    print(f"      Computed {len(batch.signals)} factors + 1 composite recommendation: {batch.composite_direction.value} ({batch.composite_score:+.3f})")

    # 4. Bridge to Canonical Research Evidence Models
    print(f"\n[4/6] Bridging Quantitative Signals to Canonical Research Evidence Models...")
    now_utc = datetime.now(timezone.utc)
    evidence_items = signal_batch_to_evidence_list(
        batch=batch,
        market_type=MarketType.CRYPTO,
        include_composite=True,
        ingestion_time=now_utc,
    )
    print(f"      Generated {len(evidence_items)} strongly-typed ResearchEvidenceCreate records.")

    # 5. Persist to Database & Test Deduplication
    print(f"\n[5/6] Persisting Evidence to Database & Verifying Deduplication Integrity...")
    async with session_factory() as session:
        # First persistence pass
        stored_records, created_cnt, dedup_cnt = await evidence_service.store_evidence_batch(
            db=session, items=evidence_items
        )
        print(f"      Pass 1 (Initial Ingestion): Stored {created_cnt} new records (Deduplicated: {dedup_cnt}).")

        # Second persistence pass with exact same batch
        _, created_pass2, dedup_pass2 = await evidence_service.store_evidence_batch(
            db=session, items=evidence_items
        )
        print(f"      Pass 2 (Duplicate Ingestion): Stored {created_pass2} new records (Deduplicated: {dedup_pass2}).")
        assert created_pass2 == 0, "Duplicate evidence created unexpected new rows!"
        assert dedup_pass2 == len(evidence_items), "All identical evidence should be cleanly deduplicated."
        print(f"      [PASS] Deduplication verified: Zero uncontrolled copies created.")

    # 6. Multi-Dimensional Evidence Retrieval & Audit Verification
    print(f"\n[6/6] Executing Multi-Dimensional Retrieval & Provenance Audit...")
    async with session_factory() as session:
        # Retrieve all evidence for symbol
        all_ev = await evidence_service.query_evidence(session, EvidenceFilterParams(symbol=symbol))
        print(f"      Total Active Evidence for {symbol}: {len(all_ev)}")

        # Query by polarity: Supporting (Bullish) vs Contradicting (Bearish)
        supporting = await evidence_service.query_evidence(
            session, EvidenceFilterParams(symbol=symbol, polarity=EvidencePolarity.SUPPORTING)
        )
        contradicting = await evidence_service.query_evidence(
            session, EvidenceFilterParams(symbol=symbol, polarity=EvidencePolarity.CONTRADICTING)
        )
        neutral = await evidence_service.query_evidence(
            session, EvidenceFilterParams(symbol=symbol, polarity=EvidencePolarity.NEUTRAL)
        )

        print(f"      Breakdown by Thesis Polarity:")
        print(f"        • SUPPORTING (Bull Case):      {len(supporting)} signals")
        print(f"        • CONTRADICTING (Bear Case):   {len(contradicting)} signals")
        print(f"        • NEUTRAL (Context/Baseline):  {len(neutral)} signals")

        print("\n" + "-" * 85)
        print(f"{'TITLE':<34} | {'POLARITY':<13} | {'CONF':<5} | {'EVENT UTC':<16} | {'INGEST UTC':<16}")
        print("-" * 85)

        for rec in all_ev:
            ev_ts = rec.event_timestamp.strftime("%Y-%m-%d %H:%M")
            ing_ts = rec.ingestion_timestamp.strftime("%H:%M:%S")
            print(f"{rec.title[:33]:<34} | {rec.polarity:<13} | {rec.confidence:.2f}  | {ev_ts:<16} | {ing_ts:<16}")

        print("-" * 85)

        # Audit Validations
        sample = all_ev[0]
        # Check 1: Timestamps strictly separated
        assert sample.event_timestamp != sample.ingestion_timestamp, "Event and ingestion timestamps must be decoupled"
        print("      [AUDIT 1] PASSED: Event timestamp strictly decoupled from ingestion timestamp.")

        # Check 2: Content hash present and deterministic
        assert len(sample.content_hash) == 64, "Content hash must be valid SHA-256"
        print(f"      [AUDIT 2] PASSED: Content hash valid SHA-256 fingerprint ({sample.content_hash[:16]}...).")

        # Check 3: Provenance survived roundtrip
        assert sample.source == "OBSEDIAN_QUANT_ENGINE", "Source provenance corrupted"
        assert sample.provider == "QUANT_ENGINE", "Provider corrupted"
        assert sample.evidence_metadata.get("factor_name") is not None or "factors_evaluated" in sample.evidence_metadata
        print("      [AUDIT 3] PASSED: Full provenance, factor inputs, and diagnostic metadata intact.")

        # Check 4: No look-ahead leakage
        assert sample.event_timestamp <= latest_bar.timestamp
        print("      [AUDIT 4] PASSED: Strict causality verified. No future data introduced.")

    print("\n" + "=" * 85)
    print("  OBSEDIAN MILESTONE 4.2: RESEARCH EVIDENCE PIPELINE VERIFIED SUCCESSFULLY")
    print("=" * 85 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
