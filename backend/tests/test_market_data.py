import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pydantic import ValidationError
from httpx import AsyncClient

from app.schemas.market import MarketType, AssetClass
from app.schemas.market_data import (
    Timeframe,
    DataProvenance,
    Instrument,
    CanonicalQuote,
    CanonicalBar,
    MarketSnapshot,
    validate_utc_timestamp,
)
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.providers.india import IndiaMarketDataProvider
from app.engines.market_data.providers.us import USMarketDataProvider
from app.engines.market_data.providers.crypto import BinanceCryptoMarketDataProvider
from app.engines.market_data.providers.sandbox import SandboxMarketDataProvider
from app.engines.market_data.validators import (
    validate_ohlc_values,
    validate_chronological_bars,
    deduplicate_bars,
)
from app.engines.market_data.engine import MarketDataEngine, market_data_engine


@pytest.fixture(autouse=True)
def setup_registries():
    # Use sandbox provider during generic market_data unit tests to keep tests fast and isolated
    MarketDataProviderRegistry.initialize()
    sandbox = SandboxMarketDataProvider()
    MarketDataProviderRegistry.register_provider(sandbox, as_default_for=[MarketType.CRYPTO])


# ------------------------------------------------------------------------------
# 1. Canonical Model & OHLC Validation Tests
# ------------------------------------------------------------------------------

def test_valid_canonical_bar():
    now_utc = datetime.now(timezone.utc)
    provenance = DataProvenance(
        provider="TEST_PROVIDER",
        source="TEST_SOURCE",
        retrieved_at=now_utc,
        source_timestamp=now_utc,
    )
    bar = CanonicalBar(
        symbol="AAPL",
        market_type=MarketType.US,
        timeframe=Timeframe.D1,
        open=Decimal("150.00"),
        high=Decimal("155.00"),
        low=Decimal("148.00"),
        close=Decimal("153.00"),
        volume=Decimal("1000000"),
        timestamp=now_utc,
        provenance=provenance,
    )
    assert bar.high >= bar.open
    assert bar.high >= bar.close
    assert bar.low <= bar.open
    assert bar.low <= bar.close


def test_invalid_ohlc_high_less_than_low():
    now_utc = datetime.now(timezone.utc)
    provenance = DataProvenance(
        provider="TEST",
        source="TEST",
        retrieved_at=now_utc,
        source_timestamp=now_utc,
    )
    with pytest.raises(ValidationError) as exc_info:
        CanonicalBar(
            symbol="AAPL",
            market_type=MarketType.US,
            timeframe=Timeframe.D1,
            open=Decimal("150.00"),
            high=Decimal("140.00"),  # high < low
            low=Decimal("145.00"),
            close=Decimal("148.00"),
            volume=Decimal("1000"),
            timestamp=now_utc,
            provenance=provenance,
        )
    assert "cannot be lower than" in str(exc_info.value)


def test_invalid_ohlc_high_less_than_open_or_close():
    now_utc = datetime.now(timezone.utc)
    provenance = DataProvenance(
        provider="TEST",
        source="TEST",
        retrieved_at=now_utc,
        source_timestamp=now_utc,
    )
    with pytest.raises(ValidationError):
        CanonicalBar(
            symbol="AAPL",
            market_type=MarketType.US,
            timeframe=Timeframe.D1,
            open=Decimal("155.00"),
            high=Decimal("150.00"),  # high < open
            low=Decimal("145.00"),
            close=Decimal("148.00"),
            volume=Decimal("1000"),
            timestamp=now_utc,
            provenance=provenance,
        )


def test_invalid_negative_price_or_volume():
    now_utc = datetime.now(timezone.utc)
    provenance = DataProvenance(
        provider="TEST",
        source="TEST",
        retrieved_at=now_utc,
        source_timestamp=now_utc,
    )
    # Negative price
    with pytest.raises(ValidationError):
        CanonicalBar(
            symbol="AAPL",
            market_type=MarketType.US,
            timeframe=Timeframe.D1,
            open=Decimal("-10.00"),
            high=Decimal("150.00"),
            low=Decimal("90.00"),
            close=Decimal("120.00"),
            volume=Decimal("1000"),
            timestamp=now_utc,
            provenance=provenance,
        )

    # Negative volume
    with pytest.raises(ValidationError):
        CanonicalBar(
            symbol="AAPL",
            market_type=MarketType.US,
            timeframe=Timeframe.D1,
            open=Decimal("100.00"),
            high=Decimal("150.00"),
            low=Decimal("90.00"),
            close=Decimal("120.00"),
            volume=Decimal("-50"),
            timestamp=now_utc,
            provenance=provenance,
        )


# ------------------------------------------------------------------------------
# 2. Strict Timestamp & UTC Normalization Tests
# ------------------------------------------------------------------------------

def test_naive_timestamp_rejected():
    naive_dt = datetime(2026, 1, 15, 12, 0, 0)  # No tzinfo
    with pytest.raises(ValueError) as exc_info:
        validate_utc_timestamp(naive_dt, "timestamp")
    assert "must be timezone-aware (UTC)" in str(exc_info.value)


def test_non_utc_offset_rejected():
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    ist_dt = datetime(2026, 1, 15, 12, 0, 0, tzinfo=ist_tz)
    with pytest.raises(ValueError) as exc_info:
        validate_utc_timestamp(ist_dt, "timestamp")
    assert "must have UTC offset" in str(exc_info.value)


def test_utc_timestamp_accepted():
    valid_utc = datetime(2026, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
    res = validate_utc_timestamp(valid_utc, "timestamp")
    assert res == valid_utc


# ------------------------------------------------------------------------------
# 3. Data Provenance Verification
# ------------------------------------------------------------------------------

def test_data_provenance_structure():
    now_utc = datetime.now(timezone.utc)
    provenance = DataProvenance(
        provider="BINANCE_PUBLIC",
        source="REST_API_TICKER",
        retrieved_at=now_utc,
        source_timestamp=now_utc,
        data_version="v3",
        metadata={"ping_ms": 12},
    )
    assert provenance.provider == "BINANCE_PUBLIC"
    assert provenance.source == "REST_API_TICKER"
    assert provenance.data_version == "v3"
    assert provenance.metadata["ping_ms"] == 12


# ------------------------------------------------------------------------------
# 4. Provider Contracts & Registry Tests
# ------------------------------------------------------------------------------

def test_provider_registry_resolution():
    MarketDataProviderRegistry.initialize()  # Default init
    india_p = MarketDataProviderRegistry.get_provider_for_market(MarketType.INDIA)
    assert isinstance(india_p, IndiaMarketDataProvider)
    assert india_p.get_provider_name() == "INDIA_NSE_PROVIDER"

    us_p = MarketDataProviderRegistry.get_provider_for_market(MarketType.US)
    assert isinstance(us_p, USMarketDataProvider)
    assert us_p.get_provider_name() == "US_EQUITY_PROVIDER"

    crypto_p = MarketDataProviderRegistry.get_provider_for_market(MarketType.CRYPTO)
    assert isinstance(crypto_p, BinanceCryptoMarketDataProvider)
    assert crypto_p.get_provider_name() == "BINANCE_PUBLIC"


@pytest.mark.asyncio
async def test_india_provider_contract():
    provider = MarketDataProviderRegistry.get_provider_for_market(MarketType.INDIA)
    inst = await provider.get_instrument_metadata("RELIANCE", MarketType.INDIA)
    assert inst is not None
    assert inst.symbol == "RELIANCE.NS"
    assert inst.base_currency == "INR"

    quote = await provider.get_quote(inst)
    assert quote.symbol == "RELIANCE.NS"
    assert quote.market_type == MarketType.INDIA
    assert quote.provenance.provider == "INDIA_NSE_PROVIDER"
    assert quote.provenance.retrieved_at.tzinfo == timezone.utc


@pytest.mark.asyncio
async def test_crypto_provider_continuous_market():
    # In sandbox test, test the sandbox provider for continuous operation
    sandbox = SandboxMarketDataProvider()
    inst = await sandbox.get_instrument_metadata("BTC/USDT", MarketType.CRYPTO)
    assert inst is not None
    assert inst.symbol == "BTC/USDT"
    assert inst.base_currency == "USDT"

    status = await sandbox.get_market_status(MarketType.CRYPTO)
    assert status["is_open"] is True
    assert status["current_session"] == "SANDBOX_SIMULATION"


# ------------------------------------------------------------------------------
# 5. Deduplication & Chronological Ordering Tests
# ------------------------------------------------------------------------------

def test_deduplicate_and_sort_bars():
    t0 = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)

    prov1 = DataProvenance(provider="P1", source="S", retrieved_at=t0, source_timestamp=t0)
    prov2 = DataProvenance(provider="P1", source="S", retrieved_at=t1, source_timestamp=t1)
    prov_duplicate_newer = DataProvenance(provider="P1", source="S", retrieved_at=t2, source_timestamp=t1)

    bar0 = CanonicalBar(symbol="AAPL", market_type=MarketType.US, timeframe=Timeframe.H1,
                        open=Decimal("100"), high=Decimal("105"), low=Decimal("99"), close=Decimal("102"),
                        volume=Decimal("100"), timestamp=t0, provenance=prov1)
    bar1 = CanonicalBar(symbol="AAPL", market_type=MarketType.US, timeframe=Timeframe.H1,
                        open=Decimal("102"), high=Decimal("107"), low=Decimal("101"), close=Decimal("106"),
                        volume=Decimal("100"), timestamp=t1, provenance=prov2)
    bar1_dup = CanonicalBar(symbol="AAPL", market_type=MarketType.US, timeframe=Timeframe.H1,
                            open=Decimal("102"), high=Decimal("108"), low=Decimal("101"), close=Decimal("107"),
                            volume=Decimal("150"), timestamp=t1, provenance=prov_duplicate_newer)

    raw_bars = [bar1, bar0, bar1_dup]
    clean_bars = deduplicate_bars(raw_bars)

    assert len(clean_bars) == 2
    assert clean_bars[0].timestamp == t0
    assert clean_bars[1].timestamp == t1
    assert clean_bars[1].high == Decimal("108")

    is_valid_order, errors = validate_chronological_bars(clean_bars)
    assert is_valid_order is True
    assert len(errors) == 0


# ------------------------------------------------------------------------------
# 6. API Endpoints Integration Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_list_instruments(async_client: AsyncClient):
    res = await async_client.get("/api/v1/market-data/instruments")
    assert res.status_code == 200
    instruments = res.json()
    assert len(instruments) > 0
    symbols = [i["symbol"] for i in instruments]
    assert "AAPL" in symbols
    assert "BTC/USDT" in symbols


@pytest.mark.asyncio
async def test_api_get_latest_quote(async_client: AsyncClient):
    res = await async_client.get("/api/v1/market-data/quotes/AAPL")
    assert res.status_code == 200
    data = res.json()
    assert data["symbol"] == "AAPL"
    assert data["market_type"] == "US"
    assert "bid" in data
    assert "ask" in data
    assert "provenance" in data
    assert data["provenance"]["provider"] == "US_EQUITY_PROVIDER"


@pytest.mark.asyncio
async def test_api_get_historical_bars(async_client: AsyncClient):
    res = await async_client.get("/api/v1/market-data/history/BTC/USDT?timeframe=1d&limit=5")
    assert res.status_code == 200
    bars = res.json()
    assert len(bars) == 5
    for i in range(1, len(bars)):
        assert bars[i]["timestamp"] > bars[i - 1]["timestamp"]


@pytest.mark.asyncio
async def test_api_get_market_status(async_client: AsyncClient):
    res = await async_client.get("/api/v1/market-data/status/CRYPTO")
    assert res.status_code == 200
    status = res.json()
    assert status["market_type"] == "CRYPTO"
    assert status["is_open"] is True


@pytest.mark.asyncio
async def test_api_get_market_snapshot(async_client: AsyncClient):
    res = await async_client.get("/api/v1/market-data/snapshots/RELIANCE.NS")
    assert res.status_code == 200
    snapshot = res.json()
    assert snapshot["instrument"]["symbol"] == "RELIANCE.NS"
    assert snapshot["instrument"]["base_currency"] == "INR"
    assert "quote" in snapshot
    assert "current_session" in snapshot


# ------------------------------------------------------------------------------
# 7. Separation of Concerns & Caching Tests
# ------------------------------------------------------------------------------

def test_adapter_and_provider_separation():
    from app.adapters.registry import MarketAdapterRegistry
    adapter = MarketAdapterRegistry.get_adapter(MarketType.INDIA)
    provider = MarketDataProviderRegistry.get_provider_for_market(MarketType.INDIA)

    assert hasattr(adapter, "validate_order_params")
    assert hasattr(adapter, "get_trading_hours_description")
    assert not hasattr(adapter, "get_historical_bars")

    assert hasattr(provider, "get_quote")
    assert hasattr(provider, "get_historical_bars")
    assert not hasattr(provider, "validate_order_params")


@pytest.mark.asyncio
async def test_market_data_cache():
    from app.engines.market_data.cache import MarketDataCache
    cache = MarketDataCache(default_quote_ttl=0.1)

    now_utc = datetime.now(timezone.utc)
    prov = DataProvenance(provider="P", source="S", retrieved_at=now_utc, source_timestamp=now_utc)
    quote = CanonicalQuote(
        symbol="AAPL", market_type=MarketType.US, bid=Decimal("150"), ask=Decimal("151"),
        last_price=Decimal("150.5"), timestamp=now_utc, provenance=prov
    )

    await cache.set_quote(quote, ttl=0.1)
    cached = await cache.get_quote("AAPL")
    assert cached is not None
    assert cached.symbol == "AAPL"

    import asyncio
    await asyncio.sleep(0.12)
    expired = await cache.get_quote("AAPL")
    assert expired is None


def test_missing_timestamp_strictly_rejected():
    with pytest.raises(ValueError) as exc:
        validate_utc_timestamp(None, "timestamp")
    assert "must not be None" in str(exc.value)


@pytest.mark.asyncio
async def test_sandbox_provider_custom_registration():
    sandbox = SandboxMarketDataProvider()
    MarketDataProviderRegistry.register_provider(sandbox, as_default_for=[MarketType.CRYPTO])

    active = MarketDataProviderRegistry.get_provider_for_market(MarketType.CRYPTO)
    assert active.get_provider_name() == "SANDBOX_PROVIDER"

    # Reset default
    MarketDataProviderRegistry.initialize()
    restored = MarketDataProviderRegistry.get_provider_for_market(MarketType.CRYPTO)
    assert restored.get_provider_name() == "BINANCE_PUBLIC"


@pytest.mark.asyncio
async def test_market_data_cache_multi_market_isolation():
    """Verifies that identical symbols in different markets (e.g. US:T vs INDIA:T) do not collide in cache."""
    from app.engines.market_data.cache import MarketDataCache
    cache = MarketDataCache()

    now_utc = datetime.now(timezone.utc)
    prov_us = DataProvenance(provider="US_PROV", source="S", retrieved_at=now_utc, source_timestamp=now_utc)
    quote_us = CanonicalQuote(
        symbol="T", market_type=MarketType.US, bid=Decimal("20.00"), ask=Decimal("20.05"),
        last_price=Decimal("20.02"), timestamp=now_utc, provenance=prov_us
    )

    prov_in = DataProvenance(provider="IN_PROV", source="S", retrieved_at=now_utc, source_timestamp=now_utc)
    quote_in = CanonicalQuote(
        symbol="T", market_type=MarketType.INDIA, bid=Decimal("500.00"), ask=Decimal("501.00"),
        last_price=Decimal("500.50"), timestamp=now_utc, provenance=prov_in
    )

    # Store both under same symbol "T" but different market types
    await cache.set_quote(quote_us, MarketType.US)
    await cache.set_quote(quote_in, MarketType.INDIA)

    cached_us = await cache.get_quote("T", MarketType.US)
    cached_in = await cache.get_quote("T", MarketType.INDIA)

    assert cached_us is not None
    assert cached_us.market_type == MarketType.US
    assert cached_us.last_price == Decimal("20.02")

    assert cached_in is not None
    assert cached_in.market_type == MarketType.INDIA
    assert cached_in.last_price == Decimal("500.50")

