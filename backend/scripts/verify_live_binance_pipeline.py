#!/usr/bin/env python3
"""
OBSEDIAN - Milestone 2.5: Live Binance Market Data End-to-End Verification Probe

Pipeline Verified:
LIVE Binance API
  -> BinanceCryptoMarketDataProvider
  -> CanonicalQuote / CanonicalBar validation
  -> MarketDataEngine
  -> Database persistence (PostgreSQL / SQLite fallback)
  -> Read back from database
  -> Assert exact quotes, OHLCV values, and provider provenance
  -> Idempotent replay check (0 duplicate rows)
"""

import asyncio
import os
import sys
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select, func

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import settings
from app.models.base import Base
from app.models.market_data import MarketInstrument, MarketQuoteLatest, MarketBar
from app.schemas.market import MarketType, AssetClass
from app.schemas.market_data import Timeframe, Instrument
from app.engines.market_data.providers.crypto import BinanceCryptoMarketDataProvider
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.engine import MarketDataEngine


async def run_probe():
    print("=" * 80)
    print("OBSEDIAN MILESTONE 2.5: LIVE BINANCE END-TO-END VERIFICATION PROBE")
    print("=" * 80)

    # 1. Setup Database Connection (PostgreSQL preferred, SQLite local fallback)
    db_url = settings.DATABASE_URL
    target_backend = "PostgreSQL"
    try:
        engine = create_async_engine(db_url, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print(f"[DB] Connected successfully to PostgreSQL at: {db_url.split('@')[-1]}")
    except Exception as e:
        print(f"[DB] PostgreSQL connection failed ({e}). Falling back to SQLite file for probe verification.")
        target_backend = "SQLite (Local Fallback)"
        db_url = "sqlite+aiosqlite:///obsedian_probe.db"
        engine = create_async_engine(db_url, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print(f"[DB] Initialized SQLite file database: obsedian_probe.db")

    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    # 2. Initialize Binance Real Provider & Engine
    print("\n[PROVIDER] Connecting to Binance Public Spot REST API (https://api.binance.com)...")
    provider = BinanceCryptoMarketDataProvider(timeout=10.0)
    MarketDataProviderRegistry.initialize()
    MarketDataProviderRegistry.register_provider(provider, as_default_for=[MarketType.CRYPTO])
    market_engine = MarketDataEngine()

    async with async_session() as session:
        # Step A: Instrument Metadata Discovery & Persistence
        print("\n[STEP A] Ingesting Instrument Metadata for BTC/USDT...")
        inst = await market_engine.get_instrument("BTC/USDT", MarketType.CRYPTO, db=session)
        print(f"  Canonical Instrument: Symbol={inst.symbol}, Market={inst.market_type.value}, TickSize={inst.tick_size}, LotSize={inst.lot_size}")
        print(f"  Binance Symbol Mapping: {inst.extra_metadata.get('binance_symbol')}")

        # Read back instrument from DB
        db_inst_res = await session.execute(select(MarketInstrument).where(MarketInstrument.symbol == "BTC/USDT"))
        db_inst = db_inst_res.scalar_one()
        assert db_inst.symbol == "BTC/USDT", "Instrument symbol mismatch in DB"
        assert db_inst.market_type == "CRYPTO", "Instrument market_type mismatch in DB"
        assert db_inst.extra_metadata.get("binance_symbol") == "BTCUSDT", "Binance symbol metadata missing in DB"
        print("  [OK] Verified instrument read-back from database.")

        # Step B: Real Quote Ingestion & Persistence
        print("\n[STEP B] Ingesting Real-Time Quote for BTC/USDT...")
        quote = await market_engine.get_latest_quote("BTC/USDT", MarketType.CRYPTO, db=session)
        print(f"  Live Bid:           ${quote.bid:,.2f}")
        print(f"  Live Ask:           ${quote.ask:,.2f}")
        print(f"  Last Price:         ${quote.last_price:,.2f}")
        print(f"  24h High:           ${quote.high_24h:,.2f} (unmanipulated from Binance ticker/24hr)")
        print(f"  24h Low:            ${quote.low_24h:,.2f}  (unmanipulated from Binance ticker/24hr)")
        print(f"  24h Volume:         {quote.volume_24h} BTC")
        print(f"  Quote Timestamp:    {quote.timestamp.isoformat()}")
        print(f"  Retrieved At:       {quote.provenance.retrieved_at.isoformat()}")
        print(f"  Provider:           {quote.provenance.provider}")
        print(f"  Source:             {quote.provenance.source}")

        # Assert Quote Sanity
        assert quote.ask >= quote.bid, f"Crossed market: ask {quote.ask} < bid {quote.bid}"
        assert quote.last_price > Decimal("0"), "Last price must be positive"
        assert quote.high_24h >= quote.low_24h, "24h High must be >= 24h Low"
        assert quote.provenance.provider == "BINANCE_PUBLIC", "Provenance provider must be BINANCE_PUBLIC"

        # Read back quote from DB
        db_quote_res = await session.execute(
            select(MarketQuoteLatest).where(MarketQuoteLatest.instrument_id == db_inst.id)
        )
        db_quote = db_quote_res.scalar_one()
        assert db_quote.provider == "BINANCE_PUBLIC", "Quote provider mismatch in DB"
        assert db_quote.source == "REST_API_TICKER", "Quote source mismatch in DB"
        assert db_quote.last_price == quote.last_price, "Quote last_price mismatch in DB"
        assert db_quote.high_24h == quote.high_24h, "Quote high_24h mismatch in DB"
        assert db_quote.low_24h == quote.low_24h, "Quote low_24h mismatch in DB"
        assert db_quote.retrieved_at.tzinfo is not None, "retrieved_at in DB must be timezone-aware"
        print("  [OK] Verified quote persistence and read-back from database.")

        # Step C: Historical OHLCV Klines Ingestion & Persistence
        print("\n[STEP C] Ingesting Historical Daily (1d) OHLCV Bars for BTC/USDT...")
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(days=5)
        bars = await market_engine.get_historical_bars(
            "BTC/USDT", MarketType.CRYPTO, Timeframe.D1, start=start_time, end=end_time, limit=5, db=session
        )
        print(f"  Retrieved {len(bars)} historical daily bars:")
        for i, b in enumerate(bars):
            print(f"    Bar {i+1}: {b.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')} | O: {b.open} | H: {b.high} | L: {b.low} | C: {b.close} | V: {b.volume}")

        # Read back bars from DB
        db_bars_res = await session.execute(
            select(MarketBar).where(MarketBar.instrument_id == db_inst.id).order_by(MarketBar.timestamp.asc())
        )
        db_bars = db_bars_res.scalars().all()
        assert len(db_bars) == len(bars), f"Expected {len(bars)} bars in DB, found {len(db_bars)}"
        for i, db_b in enumerate(db_bars):
            assert db_b.provider == "BINANCE_PUBLIC", "Bar provider mismatch in DB"
            assert db_b.source == "REST_API_KLINES", "Bar source mismatch in DB"
            assert db_b.open == bars[i].open, f"Bar {i} Open mismatch in DB"
            assert db_b.high == bars[i].high, f"Bar {i} High mismatch in DB"
            assert db_b.low == bars[i].low, f"Bar {i} Low mismatch in DB"
            assert db_b.close == bars[i].close, f"Bar {i} Close mismatch in DB"
            assert db_b.volume == bars[i].volume, f"Bar {i} Volume mismatch in DB"
            assert db_b.retrieved_at.tzinfo is not None, "Bar retrieved_at must be timezone-aware"
        print("  [OK] Verified historical bars persistence and exact read-back from database.")

        # Step D: Concurrency & Idempotency Replay
        print("\n[STEP D] Testing Concurrency & Idempotent Replay...")
        c_replay = await market_engine.persist_bars(bars, db=session)
        assert c_replay == 0, f"Expected 0 new rows on idempotent replay, got {c_replay}"
        total_bars_after = (await session.execute(
            select(func.count(MarketBar.id)).where(MarketBar.instrument_id == db_inst.id)
        )).scalar()
        assert total_bars_after == len(bars), f"Duplicate rows detected! Expected {len(bars)}, found {total_bars_after}"
        print(f"  [OK] Re-ingested {len(bars)} identical bars -> exactly 0 new rows created.")
        print(f"  [OK] Total bars in database remains {total_bars_after}. Idempotency 100% verified.")

    await engine.dispose()
    print("\n" + "=" * 80)
    print(f"VERIFICATION COMPLETE: ALL CHECKS PASSED ON {target_backend.upper()}")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(run_probe())
