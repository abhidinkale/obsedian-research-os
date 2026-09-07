from decimal import Decimal
from datetime import datetime, timezone
import pytest
from app.adapters.registry import MarketAdapterRegistry
from app.schemas.market import MarketType


def test_market_adapter_registry():
    registry_types = [a.get_market_type() for a in MarketAdapterRegistry.list_adapters()]
    assert MarketType.INDIA in registry_types
    assert MarketType.US in registry_types
    assert MarketType.CRYPTO in registry_types


def test_india_adapter_rules():
    adapter = MarketAdapterRegistry.get_adapter(MarketType.INDIA)
    assert adapter.get_base_currency() == "INR"
    assert adapter.normalize_symbol("RELIANCE") == "RELIANCE.NS"
    assert adapter.normalize_symbol("TCS.NS") == "TCS.NS"

    # Whole number quantity check for Indian equities
    valid_res = adapter.validate_order_params("INFY", Decimal("10"), Decimal("1500.50"))
    assert valid_res["valid"] is True

    # Fractional share rejection check
    fractional_res = adapter.validate_order_params("INFY", Decimal("10.5"), Decimal("1500.50"))
    assert fractional_res["valid"] is False
    assert any("integer" in err for err in fractional_res["errors"])

    # Tick size rejection check (0.05 INR required)
    bad_tick_res = adapter.validate_order_params("INFY", Decimal("10"), Decimal("1500.52"))
    assert bad_tick_res["valid"] is False
    assert any("tick size" in err for err in bad_tick_res["errors"])


def test_us_adapter_rules():
    adapter = MarketAdapterRegistry.get_adapter(MarketType.US)
    assert adapter.get_base_currency() == "USD"
    assert adapter.normalize_symbol("aapl") == "AAPL"

    # US equities allow fractional shares in modern trading
    res = adapter.validate_order_params("AAPL", Decimal("1.25"), Decimal("180.50"))
    assert res["valid"] is True

    # Invalid price check
    bad_price_res = adapter.validate_order_params("AAPL", Decimal("1"), Decimal("-5"))
    assert bad_price_res["valid"] is False


def test_crypto_adapter_rules():
    adapter = MarketAdapterRegistry.get_adapter(MarketType.CRYPTO)
    assert adapter.get_base_currency() == "USDT"
    # Crypto markets are always open 24/7
    assert adapter.is_market_open() is True
    assert adapter.get_current_session() == "CONTINUOUS_24_7"

    # Normalization
    assert adapter.normalize_symbol("BTCUSDT") == "BTC/USDT"
    assert adapter.normalize_symbol("ETH/USDT") == "ETH/USDT"

    # High decimal fractional precision
    res = adapter.validate_order_params("BTC/USDT", Decimal("0.00012345"), Decimal("65000.25"))
    assert res["valid"] is True
