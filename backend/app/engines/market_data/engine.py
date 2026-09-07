from __future__ import annotations
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import List, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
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

        # 1. Check cache
        cached = await self.cache.get_instrument(clean_symbol)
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
                    await self.cache.set_instrument(inst)
                    return inst
            except Exception as e:
                logger.debug(f"DB instrument query error: {e}")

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

        # Store in cache
        await self.cache.set_instrument(inst)

        # Persist instrument in DB if available
        if db is not None:
            try:
                stmt = select(MarketInstrument).where(
                    MarketInstrument.symbol == inst.symbol,
                    MarketInstrument.market_type == inst.market_type.value,
                )
                res = await db.execute(stmt)
                existing = res.scalar_one_or_none()
                if not existing:
                    new_db_inst = MarketInstrument(
                        symbol=inst.symbol,
                        market_type=inst.market_type.value,
                        asset_class=inst.asset_class.value,
                        name=inst.name,
                        base_currency=inst.base_currency,
                        tick_size=inst.tick_size,
                        lot_size=inst.lot_size,
                        is_tradable=inst.is_tradable,
                        extra_metadata=inst.extra_metadata,
                    )
                    db.add(new_db_inst)
                    await db.commit()
            except Exception as e:
                await db.rollback()
                logger.debug(f"Instrument DB insert handled: {e}")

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

        # 1. Check in-memory quote cache
        cached_quote = await self.cache.get_quote(clean_symbol)
        if cached_quote:
            return cached_quote

        # 2. Fetch instrument definition
        instrument = await self.get_instrument(clean_symbol, m_type, db=db)

        # 3. Delegate to registered provider
        provider = MarketDataProviderRegistry.get_provider_for_market(m_type)
        quote = await provider.get_quote(instrument)

        # Cache quote (TTL 5s)
        await self.cache.set_quote(quote, ttl=5.0)

        # Optional DB quote cache persistence
        if db is not None:
            try:
                stmt = select(MarketInstrument).where(
                    MarketInstrument.symbol == instrument.symbol,
                    MarketInstrument.market_type == instrument.market_type.value,
                )
                res = await db.execute(stmt)
                db_inst = res.scalar_one_or_none()
                if db_inst:
                    q_stmt = select(MarketQuoteLatest).where(MarketQuoteLatest.instrument_id == db_inst.id)
                    q_res = await db.execute(q_stmt)
                    db_quote = q_res.scalar_one_or_none()
                    if db_quote:
                        db_quote.bid = quote.bid
                        db_quote.ask = quote.ask
                        db_quote.last_price = quote.last_price
                        db_quote.volume_24h = quote.volume_24h
                        db_quote.high_24h = quote.high_24h
                        db_quote.low_24h = quote.low_24h
                        db_quote.timestamp = quote.timestamp
                        db_quote.provider = quote.provenance.provider
                        db_quote.source = quote.provenance.source
                        db_quote.retrieved_at = quote.provenance.retrieved_at
                    else:
                        new_q = MarketQuoteLatest(
                            instrument_id=db_inst.id,
                            bid=quote.bid,
                            ask=quote.ask,
                            last_price=quote.last_price,
                            volume_24h=quote.volume_24h,
                            high_24h=quote.high_24h,
                            low_24h=quote.low_24h,
                            timestamp=quote.timestamp,
                            provider=quote.provenance.provider,
                            source=quote.provenance.source,
                            retrieved_at=quote.provenance.retrieved_at,
                        )
                        db.add(new_q)
                    await db.commit()
            except Exception as e:
                await db.rollback()
                logger.debug(f"Quote DB insert handled: {e}")

        return quote

    async def persist_bars(self, bars: List[CanonicalBar], db: AsyncSession) -> int:
        """
        Idempotently persists a list of CanonicalBars into the market_bars database table.
        Guarantees that re-ingesting duplicate (instrument, timeframe, timestamp) bars
        does not create duplicates.
        Raises MarketDataPersistenceError on database failure instead of swallowing it.
        """
        if not bars:
            return 0

        persisted_count = 0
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

            for bar in bars:
                tf_str = bar.timeframe.value
                ts = bar.timestamp

                # Query existing bar
                check_stmt = select(MarketBar).where(
                    MarketBar.instrument_id == db_inst.id,
                    MarketBar.timeframe == tf_str,
                    MarketBar.timestamp == ts,
                )
                bar_res = await db.execute(check_stmt)
                existing_bar = bar_res.scalar_one_or_none()

                if existing_bar:
                    # Normalize retrieved_at for comparison (handling SQLite offset-naive return)
                    existing_retrieved = existing_bar.retrieved_at
                    if existing_retrieved.tzinfo is None:
                        existing_retrieved = existing_retrieved.replace(tzinfo=timezone.utc)

                    bar_retrieved = bar.provenance.retrieved_at
                    if bar_retrieved.tzinfo is None:
                        bar_retrieved = bar_retrieved.replace(tzinfo=timezone.utc)

                    if bar_retrieved >= existing_retrieved:
                        existing_bar.open = bar.open
                        existing_bar.high = bar.high
                        existing_bar.low = bar.low
                        existing_bar.close = bar.close
                        existing_bar.volume = bar.volume
                        existing_bar.provider = bar.provenance.provider
                        existing_bar.source = bar.provenance.source
                        existing_bar.retrieved_at = bar.provenance.retrieved_at
                else:
                    new_bar = MarketBar(
                        instrument_id=db_inst.id,
                        timeframe=tf_str,
                        timestamp=ts,
                        open=bar.open,
                        high=bar.high,
                        low=bar.low,
                        close=bar.close,
                        volume=bar.volume,
                        provider=bar.provenance.provider,
                        source=bar.provenance.source,
                        retrieved_at=bar.provenance.retrieved_at,
                    )
                    db.add(new_bar)
                    persisted_count += 1

            await db.commit()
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
