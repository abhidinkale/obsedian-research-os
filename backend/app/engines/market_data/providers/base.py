from __future__ import annotations
from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional, Dict, Any
from app.schemas.market import MarketType
from app.schemas.market_data import (
    Instrument,
    CanonicalQuote,
    CanonicalBar,
    Timeframe,
)


class BaseMarketDataProvider(ABC):
    """
    Abstract contract for external market data sources.
    The core intelligence layer interacts exclusively via this abstraction
    and never directly invokes vendor APIs.
    """

    @abstractmethod
    def get_provider_name(self) -> str:
        """Returns the unique identifier for this provider."""
        pass

    @abstractmethod
    def get_supported_markets(self) -> List[MarketType]:
        """Returns list of MarketTypes supported by this provider."""
        pass

    @abstractmethod
    async def get_quote(self, instrument: Instrument) -> CanonicalQuote:
        """
        Fetches the latest real-time quote for the given instrument.
        Must attach DataProvenance with strict UTC timestamps.
        """
        pass

    @abstractmethod
    async def get_historical_bars(
        self,
        instrument: Instrument,
        timeframe: Timeframe,
        start: datetime,
        end: datetime,
        limit: int = 100,
    ) -> List[CanonicalBar]:
        """
        Fetches historical OHLCV bars within the requested interval.
        Must validate all OHLC relationships and attach DataProvenance.
        """
        pass

    @abstractmethod
    async def get_instrument_metadata(
        self, symbol: str, market_type: MarketType
    ) -> Optional[Instrument]:
        """
        Retrieves instrument definitions, tick sizes, lot sizes, and tradability.
        """
        pass

    @abstractmethod
    async def get_market_status(self, market_type: MarketType) -> Dict[str, Any]:
        """
        Retrieves live session state and connectivity from the provider.
        """
        pass
