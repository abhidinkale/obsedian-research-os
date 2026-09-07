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
from app.engines.market_data.providers.base import BaseMarketDataProvider


class SandboxMarketDataProvider(BaseMarketDataProvider):
    """
    Deterministic Sandbox Provider used for automated unit testing, local simulation,
    and offline development without requiring external API credentials.
    """

    def __init__(self):
        self._quotes: Dict[str, CanonicalQuote] = {}
        self._bars: Dict[str, List[CanonicalBar]] = {}

    def get_provider_name(self) -> str:
        return "SANDBOX_PROVIDER"

    def get_supported_markets(self) -> List[MarketType]:
        return [MarketType.INDIA, MarketType.US, MarketType.CRYPTO]

    async def get_instrument_metadata(
        self, symbol: str, market_type: MarketType
    ) -> Optional[Instrument]:
        clean = symbol.strip().upper()
        currency = "INR" if market_type == MarketType.INDIA else ("USD" if market_type == MarketType.US else "USDT")
        asset_class = AssetClass.CRYPTO if market_type == MarketType.CRYPTO else AssetClass.EQUITY
        return Instrument(
            symbol=clean,
            market_type=market_type,
            asset_class=asset_class,
            base_currency=currency,
            name=f"{clean} Sandbox Instrument",
            tick_size=Decimal("0.01"),
            lot_size=Decimal("1.0"),
            is_tradable=True,
            extra_metadata={"sandbox": True},
        )

    async def get_quote(self, instrument: Instrument) -> CanonicalQuote:
        clean = instrument.symbol.strip().upper()
        if clean in self._quotes:
            return self._quotes[clean]

        now_utc = datetime.now(timezone.utc)
        provenance = DataProvenance(
            provider=self.get_provider_name(),
            source="SANDBOX_SIMULATOR",
            retrieved_at=now_utc,
            source_timestamp=now_utc,
            data_version="1.0",
        )
        return CanonicalQuote(
            symbol=instrument.symbol,
            market_type=instrument.market_type,
            bid=Decimal("100.00"),
            ask=Decimal("100.10"),
            last_price=Decimal("100.05"),
            volume_24h=Decimal("50000"),
            high_24h=Decimal("102.50"),
            low_24h=Decimal("99.00"),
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
        clean = instrument.symbol.strip().upper()
        if clean in self._bars:
            return self._bars[clean][:limit]

        bars: List[CanonicalBar] = []
        now_utc = datetime.now(timezone.utc)
        step = timeframe.seconds
        current = int(start.timestamp())
        end_ts = int(min(end.timestamp(), now_utc.timestamp()))
        count = 0

        while current <= end_ts and count < limit:
            bar_ts = datetime.fromtimestamp(current, tz=timezone.utc)
            provenance = DataProvenance(
                provider=self.get_provider_name(),
                source="SANDBOX_HISTORICAL_GENERATOR",
                retrieved_at=now_utc,
                source_timestamp=bar_ts,
                data_version="1.0",
            )
            bars.append(
                CanonicalBar(
                    symbol=instrument.symbol,
                    market_type=instrument.market_type,
                    timeframe=timeframe,
                    open=Decimal("100.00"),
                    high=Decimal("102.50"),
                    low=Decimal("99.00"),
                    close=Decimal("101.20"),
                    volume=Decimal("1000"),
                    timestamp=bar_ts,
                    provenance=provenance,
                )
            )
            current += step
            count += 1

        return bars

    async def get_market_status(self, market_type: MarketType) -> Dict[str, Any]:
        return {
            "market_type": market_type.value,
            "provider": self.get_provider_name(),
            "is_open": True,
            "current_session": "SANDBOX_SIMULATION",
            "hours_description": "Sandbox 24/7 simulation mode",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
