from __future__ import annotations
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import uuid
from typing import List, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from app.core.config import settings
from app.core.logging import logger
from app.schemas.market import MarketType, AssetClass
from app.schemas.market_data import (
    Instrument,
    CanonicalQuote,
    CanonicalBar,
    Timeframe,
    MarketSnapshot,
    validate_utc_timestamp,
)
from app.adapters.registry import MarketAdapterRegistry
from app.engines.market_data.cache import MarketDataCache
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.validators import (
    deduplicate_bars,
    validate_chronological_bars,
)
from app.engines.market_data.exceptions import MarketDataPersistenceError
from app.models.market_data import MarketInstrument, MarketBar, MarketQuoteLatest


class MarketDataEngine:
    """
    Central Market Data Engine for OBSEDIAN.
    Coordinates providers, in-memory caching, validation, and database persistence.
    The core intelligence layer interacts exclusively via this engine.
    """

    def __init__(self, cache: Optional[MarketDataCache] = None):
        self.cache = cache or MarketDataCache()

    def infer_market_type(self, symbol: str) -> MarketType:
        """Helper to deduce market type from ticker convention if not explicitly passed."""
        clean = symbol.strip().upper()
        if clean.endswith(".NS") or clean.endswith(".BO"):
            return MarketType.INDIA
        if "/" in clean or clean.endswith("USDT") or clean in ("BTC", "ETH", "SOL"):
            return MarketType.CRYPTO
        return MarketType.US

    async def get_instrument(
        self, symbol: str, market_type: Optional[MarketType] = None, db: Optional[AsyncSession] = None
    ) -> Instrument:
        """
        Retrieves canonical instrument metadata, checking cache -> db -> provider.
        In production crypto paths, external provider errors are explicitly propagated.
        """
        clean_symbol = symbol.strip().upper()
        m_type = market_type or self.infer_market_type(clean_symbol)

        # 1. Check cache (market-aware key)
        cached = await self.cache.get_instrument(clean_symbol, m_type)
        if cached:
            return cached

        # 2. Check DB if session available
        if db is not None:
            try:
                stmt = select(MarketInstrument).where(
                    MarketInstrument.symbol == clean_symbol,
                    MarketInstrument.market_type == m_type.value,
                )
                res = await db.execute(stmt)
                db_inst = res.scalar_one_or_none()
                if db_inst:
                    inst = Instrument(
                        symbol=db_inst.symbol,
                        market_type=MarketType(db_inst.market_type),
                        asset_class=AssetClass(db_inst.asset_class),
                        base_currency=db_inst.base_currency,
                        name=db_inst.name,
                        tick_size=db_inst.tick_size,
                        lot_size=db_inst.lot_size,
                        is_tradable=db_inst.is_tradable,
                        extra_metadata=db_inst.extra_metadata or {},
                    )
                    await self.cache.set_instrument(inst, m_type)
                    return inst
            except Exception as e:
                logger.error(f"DB instrument query error: {e}")
                raise MarketDataPersistenceError(f"Database error querying instrument: {e}") from e

        # 3. Fetch from provider
        provider = MarketDataProviderRegistry.get_provider_for_market(m_type)
        is_sandbox_mode = (
            m_type == MarketType.CRYPTO and settings.CRYPTO_DATA_PROVIDER.upper() == "SANDBOX"
        )

        try:
            inst = await provider.get_instrument_metadata(clean_symbol, m_type)
        except Exception as e:
            if m_type == MarketType.CRYPTO and not is_sandbox_mode:
                raise
            logger.debug(f"Provider instrument lookup failed for non-crypto/sandbox: {e}")
            inst = None

        if not inst:
            if m_type == MarketType.CRYPTO and not is_sandbox_mode:
                raise ValueError(
                    f"Real instrument metadata unavailable for crypto symbol '{clean_symbol}'"
                )

            currency = "INR" if m_type == MarketType.INDIA else ("USD" if m_type == MarketType.US else "USDT")
            asset_class = AssetClass.CRYPTO if m_type == MarketType.CRYPTO else AssetClass.EQUITY
            inst = Instrument(
                symbol=clean_symbol,
                market_type=m_type,
                asset_class=asset_class,
                base_currency=currency,
                name=f"{clean_symbol} Instrument",
                tick_size=Decimal("0.01"),
                lot_size=Decimal("1.0"),
                is_tradable=True,
            )

        # Store in cache (market-aware)
        await self.cache.set_instrument(inst, m_type)

        # Persist instrument in DB if available (concurrency-safe atomic insert/ignore)
        if db is not None:
            try:
                inst_vals = {
                    "id": uuid.uuid4(),
                    "symbol": inst.symbol,
                    "market_type": inst.market_type.value,
                    "asset_class": inst.asset_class.value,
                    "name": inst.name,
                    "base_currency": inst.base_currency,
                    "tick_size": inst.tick_size,
                    "lot_size": inst.lot_size,
                    "is_tradable": inst.is_tradable,
                    "extra_metadata": inst.extra_metadata,
                }
                bind = db.get_bind()
                dialect_name = bind.dialect.name if bind else "postgresql"
                if dialect_name == "sqlite":
                    i_stmt = sqlite_insert(MarketInstrument).values(inst_vals)
                    i_stmt = i_stmt.on_conflict_do_nothing(index_elements=["symbol", "market_type"])
                else:
                    i_stmt = pg_insert(MarketInstrument).values(inst_vals)
                    i_stmt = i_stmt.on_conflict_do_nothing(index_elements=["symbol", "market_type"])
                await db.execute(i_stmt)
                await db.commit()
            except Exception as e:
                await db.rollback()
                logger.error(f"Instrument DB insert error: {e}")
                raise MarketDataPersistenceError(f"Database error saving instrument: {e}") from e

        return inst

    async def get_latest_quote(
        self,
        symbol: str,
        market_type: Optional[MarketType] = None,
        db: Optional[AsyncSession] = None,
    ) -> CanonicalQuote:
        """
        Returns real-time quote for the given instrument with full data provenance.
        """
        clean_symbol = symbol.strip().upper()
        m_type = market_type or self.infer_market_type(clean_symbol)

        # 1. Check in-memory quote cache (market-aware key)
        cached_quote = await self.cache.get_quote(clean_symbol, m_type)
        if cached_quote:
            return cached_quote

        # 2. Fetch instrument definition
        instrument = await self.get_instrument(clean_symbol, m_type, db=db)

        # 3. Delegate to registered provider
        provider = MarketDataProviderRegistry.get_provider_for_market(m_type)
        quote = await provider.get_quote(instrument)

        # Cache quote (TTL 5s, market-aware)
        await self.cache.set_quote(quote, m_type, ttl=5.0)

        # Optional DB quote cache persistence (atomic upsert)
        if db is not None:
            try:
                stmt = select(MarketInstrument).where(
                    MarketInstrument.symbol == instrument.symbol,
                    MarketInstrument.market_type == instrument.market_type.value,
                )
                res = await db.execute(stmt)
                db_inst = res.scalar_one_or_none()
                if db_inst:
                    quote_vals = {
                        "id": uuid.uuid4(),
                        "instrument_id": db_inst.id,
                        "bid": quote.bid,
                        "ask": quote.ask,
                        "last_price": quote.last_price,
                        "volume_24h": quote.volume_24h,
                        "high_24h": quote.high_24h,
                        "low_24h": quote.low_24h,
                        "timestamp": quote.timestamp,
                        "provider": quote.provenance.provider,
                        "source": quote.provenance.source,
                        "retrieved_at": quote.provenance.retrieved_at,
                    }
                    bind = db.get_bind()
                    dialect_name = bind.dialect.name if bind else "postgresql"
                    if dialect_name == "sqlite":
                        q_stmt = sqlite_insert(MarketQuoteLatest).values(quote_vals)
                        q_stmt = q_stmt.on_conflict_do_update(
                            index_elements=["instrument_id"],
                            set_={
                                "bid": q_stmt.excluded.bid,
                                "ask": q_stmt.excluded.ask,
                                "last_price": q_stmt.excluded.last_price,
                                "volume_24h": q_stmt.excluded.volume_24h,
                                "high_24h": q_stmt.excluded.high_24h,
                                "low_24h": q_stmt.excluded.low_24h,
                                "timestamp": q_stmt.excluded.timestamp,
                                "provider": q_stmt.excluded.provider,
                                "source": q_stmt.excluded.source,
                                "retrieved_at": q_stmt.excluded.retrieved_at,
                            },
                        )
                    else:
                        q_stmt = pg_insert(MarketQuoteLatest).values(quote_vals)
                        q_stmt = q_stmt.on_conflict_do_update(
                            index_elements=["instrument_id"],
                            set_={
                                "bid": q_stmt.excluded.bid,
                                "ask": q_stmt.excluded.ask,
                                "last_price": q_stmt.excluded.last_price,
                                "volume_24h": q_stmt.excluded.volume_24h,
                                "high_24h": q_stmt.excluded.high_24h,
                                "low_24h": q_stmt.excluded.low_24h,
                                "timestamp": q_stmt.excluded.timestamp,
                                "provider": q_stmt.excluded.provider,
                                "source": q_stmt.excluded.source,
                                "retrieved_at": q_stmt.excluded.retrieved_at,
                            },
                        )
                    await db.execute(q_stmt)
                    await db.commit()
            except Exception as e:
                await db.rollback()
                logger.error(f"Quote DB insert error: {e}")
                raise MarketDataPersistenceError(f"Database error persisting quote: {e}") from e

        return quote

    async def persist_bars(self, bars: List[CanonicalBar], db: AsyncSession) -> int:
        """
        Idempotently persists a list of CanonicalBars into the market_bars database table.
        Guarantees that re-ingesting duplicate (instrument, timeframe, timestamp) bars
        does not create duplicates.

        Concurrency & Idempotency:
        The traditional SELECT-then-INSERT pattern is susceptible to race conditions
        under concurrent worker execution. We use database-native atomic upserts
        (PostgreSQL / SQLite ON CONFLICT DO UPDATE) matching the unique constraint
        uq_bar_instrument_timeframe_timestamp. Updates are applied only when incoming
        retrieved_at is equal to or greater than existing retrieved_at.
        Raises MarketDataPersistenceError on database failure instead of swallowing it.
        """
        if not bars:
            return 0

        try:
            symbol = bars[0].symbol
            m_type = bars[0].market_type

            # Ensure instrument exists in DB
            stmt = select(MarketInstrument).where(
                MarketInstrument.symbol == symbol,
                MarketInstrument.market_type == m_type.value,
            )
            res = await db.execute(stmt)
            db_inst = res.scalar_one_or_none()
            if not db_inst:
                currency = "INR" if m_type == MarketType.INDIA else ("USD" if m_type == MarketType.US else "USDT")
                asset_class = AssetClass.CRYPTO if m_type == MarketType.CRYPTO else AssetClass.EQUITY
                db_inst = MarketInstrument(
                    id=uuid.uuid4(),
                    symbol=symbol,
                    market_type=m_type.value,
                    asset_class=asset_class.value,
                    name=f"{symbol} Canonical Instrument",
                    base_currency=currency,
                    tick_size=Decimal("0.01"),
                    lot_size=Decimal("1.0"),
                    is_tradable=True,
                )
                db.add(db_inst)
                await db.commit()
                await db.refresh(db_inst)

            bind = db.get_bind()
            dialect_name = bind.dialect.name if bind else "postgresql"

            # Check row count before to determine newly inserted count
            count_stmt = select(func.count(MarketBar.id)).where(MarketBar.instrument_id == db_inst.id)
            count_before = (await db.execute(count_stmt)).scalar() or 0

            for bar in bars:
                tf_str = bar.timeframe.value
                ts = bar.timestamp
                bar_vals = {
                    "id": uuid.uuid4(),
                    "instrument_id": db_inst.id,
                    "timeframe": tf_str,
                    "timestamp": ts,
                    "open": bar.open,
                    "high": bar.high,
                    "low": bar.low,
                    "close": bar.close,
                    "volume": bar.volume,
                    "provider": bar.provenance.provider,
                    "source": bar.provenance.source,
                    "retrieved_at": bar.provenance.retrieved_at,
                }

                if dialect_name == "sqlite":
                    upsert_stmt = sqlite_insert(MarketBar).values(bar_vals)
                    upsert_stmt = upsert_stmt.on_conflict_do_update(
                        index_elements=["instrument_id", "timeframe", "timestamp"],
                        set_={
                            "open": upsert_stmt.excluded.open,
                            "high": upsert_stmt.excluded.high,
                            "low": upsert_stmt.excluded.low,
                            "close": upsert_stmt.excluded.close,
                            "volume": upsert_stmt.excluded.volume,
                            "provider": upsert_stmt.excluded.provider,
                            "source": upsert_stmt.excluded.source,
                            "retrieved_at": upsert_stmt.excluded.retrieved_at,
                        },
                        where=upsert_stmt.excluded.retrieved_at >= MarketBar.retrieved_at,
                    )
                else:
                    upsert_stmt = pg_insert(MarketBar).values(bar_vals)
                    upsert_stmt = upsert_stmt.on_conflict_do_update(
                        index_elements=["instrument_id", "timeframe", "timestamp"],
                        set_={
                            "open": upsert_stmt.excluded.open,
                            "high": upsert_stmt.excluded.high,
                            "low": upsert_stmt.excluded.low,
                            "close": upsert_stmt.excluded.close,
                            "volume": upsert_stmt.excluded.volume,
                            "provider": upsert_stmt.excluded.provider,
                            "source": upsert_stmt.excluded.source,
                            "retrieved_at": upsert_stmt.excluded.retrieved_at,
                        },
                        where=upsert_stmt.excluded.retrieved_at >= MarketBar.retrieved_at,
                    )
                await db.execute(upsert_stmt)

            await db.commit()
            count_after = (await db.execute(count_stmt)).scalar() or 0
            persisted_count = count_after - count_before
            return persisted_count
        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to persist market bars: {e}")
            raise MarketDataPersistenceError(f"Database error while persisting historical bars: {e}") from e

    async def get_historical_bars(
        self,
        symbol: str,
        market_type: Optional[MarketType] = None,
        timeframe: Timeframe = Timeframe.D1,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        limit: int = 100,
        db: Optional[AsyncSession] = None,
    ) -> List[CanonicalBar]:
        """
        Retrieves historical OHLCV bars, validates OHLC relationships,
        enforces strict UTC timestamps, deduplicates, and guarantees chronological ordering.
        Persists bars to PostgreSQL when db session is provided.
        """
        clean_symbol = symbol.strip().upper()
        m_type = market_type or self.infer_market_type(clean_symbol)

        now_utc = datetime.now(timezone.utc)
        if end is None:
            end = now_utc
        else:
            validate_utc_timestamp(end, "end")

        if start is None:
            window_secs = timeframe.seconds * limit
            start = end - timedelta(seconds=window_secs)
        else:
            validate_utc_timestamp(start, "start")

        instrument = await self.get_instrument(clean_symbol, m_type, db=db)
        provider = MarketDataProviderRegistry.get_provider_for_market(m_type)

        raw_bars = await provider.get_historical_bars(
            instrument=instrument,
            timeframe=timeframe,
            start=start,
            end=end,
            limit=limit,
        )

        # Deduplicate and sort chronologically
        clean_bars = deduplicate_bars(raw_bars)

        # Validate chronological ordering
        valid_order, errors = validate_chronological_bars(clean_bars)
        if not valid_order:
            raise ValueError(f"Provider returned invalid chronological bars: {errors}")

        # Persist into database if session provided
        if db is not None and clean_bars:
            await self.persist_bars(clean_bars, db=db)

        return clean_bars

    async def get_market_status(self, market_type: MarketType) -> Dict[str, Any]:
        """Returns market session and hours information."""
        adapter = MarketAdapterRegistry.get_adapter(market_type)
        provider = MarketDataProviderRegistry.get_provider_for_market(market_type)
        now_utc = datetime.now(timezone.utc)

        status_info = await provider.get_market_status(market_type)
        status_info.update({
            "is_open": adapter.is_market_open(now_utc),
            "current_session": adapter.get_current_session(now_utc),
            "hours_description": adapter.get_trading_hours_description(),
            "server_time_utc": now_utc.isoformat(),
        })
        return status_info

    async def get_snapshot(
        self, symbol: str, market_type: Optional[MarketType] = None, db: Optional[AsyncSession] = None
    ) -> MarketSnapshot:
        """
        Returns a unified market snapshot for an instrument.
        All pricing and 24h metrics are populated directly from real market data (never fabricated).
        """
        clean_symbol = symbol.strip().upper()
        m_type = market_type or self.infer_market_type(clean_symbol)

        instrument = await self.get_instrument(clean_symbol, m_type, db=db)
        quote = await self.get_latest_quote(clean_symbol, m_type, db=db)
        status = await self.get_market_status(m_type)

        # Real 24h high/low directly from quote; zero synthetic +/- 5.00 calculation!
        return MarketSnapshot(
            instrument=instrument,
            quote=quote,
            current_session=status.get("current_session", "UNKNOWN"),
            is_open=status.get("is_open", False),
            high_24h=quote.high_24h,
            low_24h=quote.low_24h,
            volume_24h=quote.volume_24h,
            timestamp=datetime.now(timezone.utc),
        )


# Global engine instance
market_data_engine = MarketDataEngine()
