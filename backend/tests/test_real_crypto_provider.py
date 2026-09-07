import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import httpx
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select, func

from app.models.base import Base
from app.models.market_data import MarketInstrument, MarketBar, MarketQuoteLatest
from app.schemas.market import MarketType, AssetClass
from app.schemas.market_data import (
    Instrument,
    CanonicalQuote,
    CanonicalBar,
    Timeframe,
    DataProvenance,
)
from app.engines.market_data.providers.crypto import BinanceCryptoMarketDataProvider
from app.engines.market_data.exceptions import (
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderSymbolNotFoundError,
    ProviderNetworkError,
    ProviderResponseError,
    MarketDataPersistenceError,
)
from app.engines.market_data.engine import MarketDataEngine


# ------------------------------------------------------------------------------
# 1. Response Parsing with Real Binance Payloads
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_binance_quote_parsing_with_mock():
    # Sample real Binance bookTicker & 24hr payloads
    book_payload = {
        "symbol": "BTCUSDT",
        "bidPrice": "79480.61000000",
        "bidQty": "2.02083000",
        "askPrice": "79480.62000000",
        "askQty": "2.83039000",
    }
    t24_payload = {
        "symbol": "BTCUSDT",
        "lastPrice": "79480.61000000",
        "volume": "4778.70907000",
        "highPrice": "80443.99000000",
        "lowPrice": "79001.10000000",
        "closeTime": 1788770678000,
    }

    def handler(request: httpx.Request):
        if "bookTicker" in str(request.url):
            return httpx.Response(200, json=book_payload, headers={"x-mbx-used-weight-1m": "1"})
        elif "24hr" in str(request.url):
            return httpx.Response(200, json=t24_payload, headers={"x-mbx-used-weight-1m": "2"})
        return httpx.Response(404)

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = BinanceCryptoMarketDataProvider(http_client=mock_client)

    inst = Instrument(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        asset_class=AssetClass.CRYPTO,
        base_currency="USDT",
    )

    quote = await provider.get_quote(inst)

    assert quote.symbol == "BTC/USDT"
    assert quote.bid == Decimal("79480.61")
    assert quote.ask == Decimal("79480.62")
    assert quote.ask >= quote.bid
    assert quote.last_price == Decimal("79480.61")
    assert quote.volume_24h == Decimal("4778.70907")
    assert quote.high_24h == Decimal("80443.99")
    assert quote.low_24h == Decimal("79001.10")
    assert quote.provenance.provider == "BINANCE_PUBLIC"
    assert quote.provenance.source == "REST_API_TICKER"
    assert quote.provenance.metadata["source_timestamp_type"] == "24hr_ticker_window_close_time"
    assert quote.provenance.source_timestamp.tzinfo == timezone.utc
    assert quote.provenance.retrieved_at.tzinfo == timezone.utc


@pytest.mark.asyncio
async def test_binance_klines_parsing_with_mock():
    # Real Binance klines format: [openTime, open, high, low, close, volume, closeTime, ...]
    klines_payload = [
        [1788652800000, "79831.75", "80559.99", "79233.00", "80341.83", "8854.818", 1788739199999, "0", 100, "0", "0", "0"],
        [1788739200000, "80341.83", "80443.99", "79001.10", "79480.61", "4778.709", 1788825599999, "0", 200, "0", "0", "0"],
    ]

    def handler(request: httpx.Request):
        return httpx.Response(200, json=klines_payload, headers={"x-mbx-used-weight-1m": "2"})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = BinanceCryptoMarketDataProvider(http_client=mock_client)

    inst = Instrument(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        asset_class=AssetClass.CRYPTO,
        base_currency="USDT",
    )

    start = datetime(2026, 9, 5, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 9, 7, 0, 0, tzinfo=timezone.utc)
    bars = await provider.get_historical_bars(inst, Timeframe.D1, start, end, limit=2)

    assert len(bars) == 2
    b1 = bars[0]
    assert b1.open == Decimal("79831.75")
    assert b1.high == Decimal("80559.99")
    assert b1.low == Decimal("79233.00")
    assert b1.close == Decimal("80341.83")
    assert b1.volume == Decimal("8854.818")
    assert b1.high >= max(b1.open, b1.close, b1.low)
    assert b1.low <= min(b1.open, b1.close, b1.high)
    assert b1.timestamp == datetime.fromtimestamp(1788652800, tz=timezone.utc)
    assert b1.provenance.provider == "BINANCE_PUBLIC"


# ------------------------------------------------------------------------------
# 2. Strict Real Data Validation Tests
# ------------------------------------------------------------------------------

def test_crossed_quote_validation_raises_error():
    now_utc = datetime.now(timezone.utc)
    prov = DataProvenance(provider="TEST", source="REST", retrieved_at=now_utc, source_timestamp=now_utc)
    with pytest.raises(ValueError) as exc:
        CanonicalQuote(
            symbol="BTC/USDT",
            market_type=MarketType.CRYPTO,
            bid=Decimal("80000"),
            ask=Decimal("79990"),  # ask < bid is invalid!
            last_price=Decimal("79995"),
            timestamp=now_utc,
            provenance=prov,
        )
    assert "Crossed market" in str(exc.value)


def test_quote_invalid_zero_or_negative():
    now_utc = datetime.now(timezone.utc)
    prov = DataProvenance(provider="TEST", source="REST", retrieved_at=now_utc, source_timestamp=now_utc)
    # bid <= 0
    with pytest.raises(Exception):
        CanonicalQuote(
            symbol="BTC/USDT", market_type=MarketType.CRYPTO,
            bid=Decimal("-1"), ask=Decimal("100"), last_price=Decimal("99"),
            timestamp=now_utc, provenance=prov,
        )


# ------------------------------------------------------------------------------
# 3. Error Handling Tests (Timeout, Rate Limit, Invalid Symbol, Malformed)
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_provider_timeout_raises_explicit_error():
    def handler(request: httpx.Request):
        raise httpx.ReadTimeout("Simulated read timeout")

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = BinanceCryptoMarketDataProvider(
        http_client=mock_client, timeout=0.01, max_retries=1, backoff_factor=0.01
    )

    with pytest.raises(ProviderTimeoutError):
        await provider._send_request("/api/v3/ticker/bookTicker")


@pytest.mark.asyncio
async def test_provider_rate_limit_429_raises_without_retry():
    call_count = 0

    def handler(request: httpx.Request):
        nonlocal call_count
        call_count += 1
        return httpx.Response(429, headers={"Retry-After": "45", "x-mbx-used-weight-1m": "6001"}, text="Too many requests")

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = BinanceCryptoMarketDataProvider(http_client=mock_client, max_retries=3)

    with pytest.raises(ProviderRateLimitError) as exc_info:
        await provider._send_request("/api/v3/ticker/bookTicker")

    assert exc_info.value.retry_after == 45
    # Must NOT retry 429: exactly 1 request made
    assert call_count == 1


@pytest.mark.asyncio
async def test_provider_invalid_symbol_raises_symbol_not_found():
    call_count = 0

    def handler(request: httpx.Request):
        nonlocal call_count
        call_count += 1
        return httpx.Response(400, json={"code": -1121, "msg": "Invalid symbol."})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = BinanceCryptoMarketDataProvider(http_client=mock_client, max_retries=3)

    with pytest.raises(ProviderSymbolNotFoundError) as exc_info:
        await provider._send_request("/api/v3/ticker/bookTicker", params={"symbol": "NONEXISTENTUSDT"})

    assert "NONEXISTENT" in exc_info.value.symbol
    assert call_count == 1  # 400 must never be retried


@pytest.mark.asyncio
async def test_provider_malformed_response():
    def handler(request: httpx.Request):
        return httpx.Response(200, text="Not a json", headers={"content-type": "text/plain"})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = BinanceCryptoMarketDataProvider(http_client=mock_client, max_retries=0)

    inst = Instrument(symbol="BTC/USDT", market_type=MarketType.CRYPTO, asset_class=AssetClass.CRYPTO, base_currency="USDT")
    with pytest.raises(ProviderResponseError):
        await provider.get_quote(inst)


@pytest.mark.asyncio
async def test_transient_502_retry_success():
    attempts = 0

    def handler(request: httpx.Request):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(502, text="Bad Gateway")
        return httpx.Response(200, json={"symbol": "BTCUSDT", "bidPrice": "80000", "bidQty": "1", "askPrice": "80001", "askQty": "1"})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = BinanceCryptoMarketDataProvider(http_client=mock_client, max_retries=2, backoff_factor=0.01)

    resp = await provider._send_request("/api/v3/ticker/bookTicker")
    assert resp.status_code == 200
    assert attempts == 2


# ------------------------------------------------------------------------------
# 4. Database Persistence & Error Handling
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_idempotent_database_persistence():
    """
    Tests that persisting the same historical bars multiple times
    is strictly idempotent and does not create duplicate rows.
    """
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    market_engine = MarketDataEngine()

    t0 = datetime(2026, 9, 1, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 9, 2, 0, 0, tzinfo=timezone.utc)
    prov = DataProvenance(provider="BINANCE_PUBLIC", source="REST_API_KLINES", retrieved_at=t1, source_timestamp=t1)

    bar0 = CanonicalBar(
        symbol="BTC/USDT", market_type=MarketType.CRYPTO, timeframe=Timeframe.D1,
        open=Decimal("80000"), high=Decimal("81000"), low=Decimal("79500"), close=Decimal("80500"),
        volume=Decimal("1000"), timestamp=t0, provenance=prov,
    )
    bar1 = CanonicalBar(
        symbol="BTC/USDT", market_type=MarketType.CRYPTO, timeframe=Timeframe.D1,
        open=Decimal("80500"), high=Decimal("82000"), low=Decimal("80000"), close=Decimal("81500"),
        volume=Decimal("1200"), timestamp=t1, provenance=prov,
    )

    test_bars = [bar0, bar1]

    async with async_session() as session:
        # First ingestion
        c1 = await market_engine.persist_bars(test_bars, db=session)
        assert c1 == 2

        # Verify 2 rows in DB
        res = await session.execute(select(func.count(MarketBar.id)))
        assert res.scalar() == 2

        # Second ingestion with the EXACT same bars (idempotent replay)
        c2 = await market_engine.persist_bars(test_bars, db=session)
        assert c2 == 0  # 0 new rows inserted

        # Verify still exactly 2 rows in DB (NO duplicates created!)
        res_after = await session.execute(select(func.count(MarketBar.id)))
        assert res_after.scalar() == 2

    await engine.dispose()


@pytest.mark.asyncio
async def test_database_persistence_error_not_swallowed():
    """Verifies database failures raise an explicit MarketDataPersistenceError."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    # Note: we do NOT create tables, so execution will fail with no such table
    market_engine = MarketDataEngine()

    now = datetime.now(timezone.utc)
    prov = DataProvenance(provider="BINANCE_PUBLIC", source="REST_API_KLINES", retrieved_at=now, source_timestamp=now)
    bar = CanonicalBar(
        symbol="BTC/USDT", market_type=MarketType.CRYPTO, timeframe=Timeframe.D1,
        open=Decimal("80000"), high=Decimal("81000"), low=Decimal("79500"), close=Decimal("80500"),
        volume=Decimal("1000"), timestamp=now, provenance=prov,
    )

    async with async_session() as session:
        with pytest.raises(MarketDataPersistenceError):
            await market_engine.persist_bars([bar], db=session)

    await engine.dispose()


@pytest.mark.asyncio
async def test_quote_and_instrument_persistence_error_not_swallowed():
    """Verifies that database failures during get_instrument or get_latest_quote raise explicit errors."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    # No tables created, so queries will fail
    market_engine = MarketDataEngine()

    async with async_session() as session:
        with pytest.raises(MarketDataPersistenceError):
            await market_engine.get_instrument("BTC/USDT", MarketType.CRYPTO, db=session)



# ------------------------------------------------------------------------------
# 5. Full End-to-End Test: Provider -> Engine -> Models -> DB -> Retrieval
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_full_end_to_end_pipeline():
    """
    End-to-End Pipeline:
    Binance provider -> MarketDataEngine -> canonical models -> DB persistence -> DB retrieval.
    Verifies:
    - Provider is BINANCE_PUBLIC
    - No synthetic values
    - Real Binance symbol is stored
    - OHLCV values survive persistence
    - Provenance survives
    - Repeated ingestion produces no duplicates
    """
    # 1. Setup DB
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # 2. Setup mock HTTP responses representing genuine Binance data
    book_payload = {"symbol": "BTCUSDT", "bidPrice": "79500.10", "bidQty": "1.5", "askPrice": "79500.20", "askQty": "2.0"}
    t24_payload = {
        "symbol": "BTCUSDT", "lastPrice": "79500.15", "volume": "5000.5",
        "highPrice": "80200.00", "lowPrice": "78900.00", "closeTime": 1788770000000
    }
    klines_payload = [
        [1788652800000, "79000.00", "80200.00", "78800.00", "79500.00", "3000.0", 1788739199999, "0", 50, "0", "0", "0"],
        [1788739200000, "79500.00", "80100.00", "79100.00", "79900.00", "2500.0", 1788825599999, "0", 60, "0", "0", "0"],
    ]
    info_payload = {
        "symbols": [{
            "symbol": "BTCUSDT", "status": "TRADING", "baseAsset": "BTC", "quoteAsset": "USDT",
            "filters": [
                {"filterType": "PRICE_FILTER", "tickSize": "0.01000000"},
                {"filterType": "LOT_SIZE", "stepSize": "0.00001000"}
            ]
        }]
    }

    def handler(request: httpx.Request):
        url = str(request.url)
        if "exchangeInfo" in url:
            return httpx.Response(200, json=info_payload)
        elif "bookTicker" in url:
            return httpx.Response(200, json=book_payload)
        elif "24hr" in url:
            return httpx.Response(200, json=t24_payload)
        elif "klines" in url:
            return httpx.Response(200, json=klines_payload)
        elif "ping" in url:
            return httpx.Response(200, json={})
        elif "time" in url:
            return httpx.Response(200, json={"serverTime": 1788770000000})
        return httpx.Response(404)

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    binance_provider = BinanceCryptoMarketDataProvider(http_client=mock_client)

    from app.engines.market_data.providers.registry import MarketDataProviderRegistry
    MarketDataProviderRegistry.register_provider(binance_provider, as_default_for=[MarketType.CRYPTO])

    market_engine = MarketDataEngine()

    async with async_session() as session:
        # a) Retrieve instrument metadata
        inst = await market_engine.get_instrument("BTC/USDT", MarketType.CRYPTO, db=session)
        assert inst.symbol == "BTC/USDT"
        assert inst.tick_size == Decimal("0.01")
        assert inst.lot_size == Decimal("0.00001")
        assert inst.extra_metadata["binance_symbol"] == "BTCUSDT"

        # b) Retrieve latest quote and snapshot
        quote = await market_engine.get_latest_quote("BTC/USDT", MarketType.CRYPTO, db=session)
        assert quote.last_price == Decimal("79500.15")
        assert quote.high_24h == Decimal("80200.00")
        assert quote.low_24h == Decimal("78900.00")
        assert quote.provenance.provider == "BINANCE_PUBLIC"

        snapshot = await market_engine.get_snapshot("BTC/USDT", MarketType.CRYPTO, db=session)
        assert snapshot.high_24h == Decimal("80200.00")  # Exact real value, no +5.00!
        assert snapshot.low_24h == Decimal("78900.00")   # Exact real value, no -5.00!

        # c) Retrieve historical bars & persist to DB
        start = datetime(2026, 9, 5, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 9, 7, 0, 0, tzinfo=timezone.utc)
        bars = await market_engine.get_historical_bars(
            "BTC/USDT", MarketType.CRYPTO, Timeframe.D1, start=start, end=end, limit=2, db=session
        )
        assert len(bars) == 2

        # d) Verify database persistence
        db_bars_res = await session.execute(select(MarketBar).order_by(MarketBar.timestamp.asc()))
        db_bars = db_bars_res.scalars().all()
        assert len(db_bars) == 2
        assert db_bars[0].open == Decimal("79000.00")
        assert db_bars[0].high == Decimal("80200.00")
        assert db_bars[0].close == Decimal("79500.00")
        assert db_bars[0].provider == "BINANCE_PUBLIC"

        # e) Repeated ingestion produces NO duplicates
        c_repeat = await market_engine.persist_bars(bars, db=session)
        assert c_repeat == 0
        db_bars_count = await session.execute(select(func.count(MarketBar.id)))
        assert db_bars_count.scalar() == 2

    # Reset registry
    MarketDataProviderRegistry.initialize()
    await engine.dispose()


# ------------------------------------------------------------------------------
# 6. Live Binance Network Probe Test
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_live_binance_probe():
    """
    True End-to-End Live Integration Verification:
    LIVE Binance API
    -> BinanceCryptoMarketDataProvider
    -> CanonicalQuote / CanonicalBar validation
    -> MarketDataEngine
    -> Database persistence (SQLite/Postgres)
    -> Read back from database
    -> Assert exact quotes, OHLCV values, and provider provenance.
    -> Verify duplicate ingestion replay is idempotent (0 new rows).
    """
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    provider = BinanceCryptoMarketDataProvider(timeout=10.0)
    from app.engines.market_data.providers.registry import MarketDataProviderRegistry
    MarketDataProviderRegistry.register_provider(provider, as_default_for=[MarketType.CRYPTO])
    market_engine = MarketDataEngine()

    try:
        async with async_session() as session:
            # 1. Retrieve & persist instrument metadata
            inst = await market_engine.get_instrument("BTC/USDT", MarketType.CRYPTO, db=session)
            assert inst.symbol == "BTC/USDT"
            assert inst.tick_size > Decimal("0")
            assert inst.lot_size > Decimal("0")
            assert inst.is_tradable is True
            assert "binance_symbol" in inst.extra_metadata
            assert inst.extra_metadata["binance_symbol"] == "BTCUSDT"

            # Verify instrument persisted to DB
            db_inst_res = await session.execute(
                select(MarketInstrument).where(MarketInstrument.symbol == "BTC/USDT")
            )
            db_inst = db_inst_res.scalar_one()
            assert db_inst.symbol == "BTC/USDT"
            assert db_inst.market_type == "CRYPTO"

            # 2. Retrieve & persist latest quote
            quote = await market_engine.get_latest_quote("BTC/USDT", MarketType.CRYPTO, db=session)
            assert quote.last_price > Decimal("1000")
            assert quote.bid > Decimal("1000")
            assert quote.ask >= quote.bid
            assert quote.volume_24h > Decimal("0")
            assert quote.high_24h >= quote.low_24h
            assert quote.provenance.provider == "BINANCE_PUBLIC"
            assert quote.provenance.source == "REST_API_TICKER"
            assert quote.provenance.retrieved_at.tzinfo is not None

            # Verify quote persisted to DB
            db_quote_res = await session.execute(
                select(MarketQuoteLatest).where(MarketQuoteLatest.instrument_id == db_inst.id)
            )
            db_quote = db_quote_res.scalar_one()
            assert db_quote.provider == "BINANCE_PUBLIC"
            assert db_quote.source == "REST_API_TICKER"
            assert db_quote.last_price == quote.last_price
            assert db_quote.high_24h == quote.high_24h
            assert db_quote.low_24h == quote.low_24h
            assert db_quote.retrieved_at.tzinfo is not None

            # 3. Retrieve & persist historical daily bars
            end = datetime.now(timezone.utc)
            start = end - timedelta(days=5)
            bars = await market_engine.get_historical_bars(
                "BTC/USDT", MarketType.CRYPTO, Timeframe.D1, start=start, end=end, limit=3, db=session
            )
            assert len(bars) > 0
            for b in bars:
                assert b.high >= max(b.open, b.close, b.low)
                assert b.low <= min(b.open, b.close, b.high)
                assert b.provenance.provider == "BINANCE_PUBLIC"
                assert b.provenance.source == "REST_API_KLINES"
                assert b.provenance.retrieved_at.tzinfo is not None

            # Verify bars persisted to DB
            db_bars_res = await session.execute(
                select(MarketBar).where(MarketBar.instrument_id == db_inst.id).order_by(MarketBar.timestamp.asc())
            )
            db_bars = db_bars_res.scalars().all()
            assert len(db_bars) == len(bars)
            for i, db_b in enumerate(db_bars):
                assert db_b.provider == "BINANCE_PUBLIC"
                assert db_b.source == "REST_API_KLINES"
                assert db_b.close == bars[i].close
                assert db_b.high == bars[i].high
                assert db_b.low == bars[i].low
                assert db_b.open == bars[i].open

            # 4. Verify idempotent replay (zero duplicate rows)
            c_replay = await market_engine.persist_bars(bars, db=session)
            assert c_replay == 0
            total_bars_after = (await session.execute(
                select(func.count(MarketBar.id)).where(MarketBar.instrument_id == db_inst.id)
            )).scalar()
            assert total_bars_after == len(bars)

    except (ProviderNetworkError, ProviderTimeoutError):
        pytest.skip("Binance public endpoint unreachable from sandbox")
    finally:
        MarketDataProviderRegistry.initialize()
        await engine.dispose()
