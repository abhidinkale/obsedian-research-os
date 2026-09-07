"""
OBSEDIAN Market Data Engine
Canonical abstraction layer for quotes, historical OHLCV, and instrument metadata.
"""
from typing import Protocol, List, Optional
from datetime import datetime
from app.schemas.market import MarketType
from app.schemas.market_data import (
    CanonicalQuote,
    CanonicalBar,
    Timeframe,
    Instrument,
    MarketSnapshot,
)
from app.engines.market_data.engine import MarketDataEngine, market_data_engine
from app.engines.market_data.cache import MarketDataCache
from app.engines.market_data.providers.base import BaseMarketDataProvider
from app.engines.market_data.providers.registry import MarketDataProviderRegistry


class MarketDataEngineProtocol(Protocol):
    """Protocol satisfied by MarketDataEngine for core intelligence agents."""
    async def get_latest_quote(
        self, symbol: str, market_type: Optional[MarketType] = None
    ) -> CanonicalQuote: ...

    async def get_historical_bars(
        self,
        symbol: str,
        market_type: Optional[MarketType] = None,
        timeframe: Timeframe = Timeframe.D1,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        limit: int = 100,
    ) -> List[CanonicalBar]: ...

    async def get_instrument(
        self, symbol: str, market_type: Optional[MarketType] = None
    ) -> Instrument: ...


__all__ = [
    "MarketDataEngineProtocol",
    "MarketDataEngine",
    "market_data_engine",
    "MarketDataCache",
    "BaseMarketDataProvider",
    "MarketDataProviderRegistry",
]
