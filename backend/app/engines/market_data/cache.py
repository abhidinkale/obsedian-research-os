from __future__ import annotations
import asyncio
import time
from typing import Dict, Any, Optional
from app.schemas.market_data import CanonicalQuote, Instrument


class MarketDataCache:
    """
    High-performance in-memory TTL cache for quotes and instruments.
    Thread-safe and asynchronous.
    """

    def __init__(self, default_quote_ttl: float = 5.0, default_instrument_ttl: float = 300.0):
        self._quote_ttl = default_quote_ttl
        self._instrument_ttl = default_instrument_ttl
        self._quotes: Dict[str, Tuple[float, CanonicalQuote]] = {}
        self._instruments: Dict[str, Tuple[float, Instrument]] = {}
        self._lock = asyncio.Lock()

    async def get_quote(self, symbol: str) -> Optional[CanonicalQuote]:
        clean = symbol.strip().upper()
        async with self._lock:
            entry = self._quotes.get(clean)
            if entry is None:
                return None
            expiry, quote = entry
            if time.monotonic() > expiry:
                del self._quotes[clean]
                return None
            return quote

    async def set_quote(self, quote: CanonicalQuote, ttl: Optional[float] = None) -> None:
        clean = quote.symbol.strip().upper()
        expiry = time.monotonic() + (ttl if ttl is not None else self._quote_ttl)
        async with self._lock:
            self._quotes[clean] = (expiry, quote)

    async def get_instrument(self, symbol: str) -> Optional[Instrument]:
        clean = symbol.strip().upper()
        async with self._lock:
            entry = self._instruments.get(clean)
            if entry is None:
                return None
            expiry, instrument = entry
            if time.monotonic() > expiry:
                del self._instruments[clean]
                return None
            return instrument

    async def set_instrument(self, instrument: Instrument, ttl: Optional[float] = None) -> None:
        clean = instrument.symbol.strip().upper()
        expiry = time.monotonic() + (ttl if ttl is not None else self._instrument_ttl)
        async with self._lock:
            self._instruments[clean] = (expiry, instrument)

    async def clear(self) -> None:
        async with self._lock:
            self._quotes.clear()
            self._instruments.clear()
