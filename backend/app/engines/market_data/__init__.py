"""
1. Market Data Engine
Ingests real-time and historical pricing, order books, and aggregates canonical bars.
"""
from typing import Protocol, List
from app.schemas.market import CanonicalQuote, CanonicalBar, MarketType

class MarketDataEngineProtocol(Protocol):
    async def get_latest_quote(self, symbol: str, market_type: MarketType) -> CanonicalQuote: ...
    async def get_historical_bars(self, symbol: str, market_type: MarketType, timeframe: str) -> List[CanonicalBar]: ...
