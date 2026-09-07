from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Dict, Any
from app.schemas.market import MarketType, AssetClass
from app.schemas.market_data import (
    Instrument,
    CanonicalQuote,
    CanonicalBar,
    Timeframe,
    DataProvenance,
)
from app.adapters.registry import MarketAdapterRegistry
from app.engines.market_data.providers.base import BaseMarketDataProvider


class CryptoMarketDataProvider(BaseMarketDataProvider):
    """
    Provider implementation for 24/7 continuous digital assets.
    """

    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        self.api_key = api_key
        self.base_url = base_url or "https://api.binance.com"
        self._adapter = MarketAdapterRegistry.get_adapter(MarketType.CRYPTO)

    def get_provider_name(self) -> str:
        return "CRYPTO_GLOBAL_PROVIDER"

    def get_supported_markets(self) -> List[MarketType]:
        return [MarketType.CRYPTO]

    async def get_instrument_metadata(
        self, symbol: str, market_type: MarketType
    ) -> Optional[Instrument]:
        if market_type != MarketType.CRYPTO:
            return None
        norm_symbol = self._adapter.normalize_symbol(symbol)
        return Instrument(
            symbol=norm_symbol,
            market_type=MarketType.CRYPTO,
            asset_class=AssetClass.CRYPTO,
            base_currency="USDT",
            name=f"{norm_symbol} Continuous Pair",
            tick_size=Decimal("0.0001"),
            lot_size=Decimal("0.0001"),
            is_tradable=True,
            extra_metadata={"pair": norm_symbol, "continuous": True},
        )

    async def get_quote(self, instrument: Instrument) -> CanonicalQuote:
        now_utc = datetime.now(timezone.utc)
        provenance = DataProvenance(
            provider=self.get_provider_name(),
            source="CRYPTO_TICKER_STREAM",
            retrieved_at=now_utc,
            source_timestamp=now_utc,
            data_version="1.0",
            metadata={"session": "CONTINUOUS_24_7"},
        )
        ref_price = Decimal("65000.00") if "BTC" in instrument.symbol else Decimal("3500.00")
        spread = Decimal("0.50")

        return CanonicalQuote(
            symbol=instrument.symbol,
            market_type=MarketType.CRYPTO,
            bid=ref_price - spread,
            ask=ref_price + spread,
            last_price=ref_price,
            volume_24h=Decimal("125000.5"),
            timestamp=now_utc,
            provenance=provenance,
        )

    async def get_historical_bars(
        self,
        instrument: Instrument,
        timeframe: Timeframe,
        start: datetime,
        end: datetime,
        limit: int = 100,
    ) -> List[CanonicalBar]:
        bars: List[CanonicalBar] = []
        now_utc = datetime.now(timezone.utc)
        step_seconds = timeframe.seconds
        start_ts = int(start.timestamp())
        end_ts = int(min(end.timestamp(), now_utc.timestamp()))

        base_px = Decimal("65000.00") if "BTC" in instrument.symbol else Decimal("3500.00")
        current_time = start_ts
        count = 0

        while current_time <= end_ts and count < limit:
            bar_utc = datetime.fromtimestamp(current_time, tz=timezone.utc)
            provenance = DataProvenance(
                provider=self.get_provider_name(),
                source="CRYPTO_KLINES",
                retrieved_at=now_utc,
                source_timestamp=bar_utc,
                data_version="1.0",
            )
            open_px = base_px
            close_px = base_px + Decimal("50.00")
            high_px = base_px + Decimal("120.00")
            low_px = base_px - Decimal("80.00")

            bars.append(
                CanonicalBar(
                    symbol=instrument.symbol,
                    market_type=MarketType.CRYPTO,
                    timeframe=timeframe,
                    open=open_px,
                    high=high_px,
                    low=low_px,
                    close=close_px,
                    volume=Decimal("350.25"),
                    timestamp=bar_utc,
                    provenance=provenance,
                )
            )
            current_time += step_seconds
            count += 1

        return bars

    async def get_market_status(self, market_type: MarketType) -> Dict[str, Any]:
        now_utc = datetime.now(timezone.utc)
        return {
            "market_type": MarketType.CRYPTO.value,
            "provider": self.get_provider_name(),
            "is_open": True,
            "current_session": "CONTINUOUS_24_7",
            "hours_description": "24/7/365 continuous trading",
            "timestamp": now_utc.isoformat(),
        }
