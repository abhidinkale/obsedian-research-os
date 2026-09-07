from __future__ import annotations
import asyncio
import time
from typing import Dict, Any, Optional, Tuple, Union
from app.schemas.market import MarketType
from app.schemas.market_data import CanonicalQuote, Instrument


class MarketDataCache:
    """
    High-performance in-memory TTL cache for quotes and instruments.
    Uses market-aware composite keys (market_type:symbol) to prevent
    cross-market collisions. Thread-safe and asynchronous.
    """

    def __init__(self, default_quote_ttl: float = 5.0, default_instrument_ttl: float = 300.0):
        self._quote_ttl = default_quote_ttl
        self._instrument_ttl = default_instrument_ttl
        self._quotes: Dict[str, Tuple[float, CanonicalQuote]] = {}
        self._instruments: Dict[str, Tuple[float, Instrument]] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def _make_key(market_type: Optional[Union[MarketType, str]], symbol: str) -> str:
        clean_sym = symbol.strip().upper()
        if market_type is None:
            return f"DEFAULT:{clean_sym}"
        m_str = market_type.value if isinstance(market_type, MarketType) else str(market_type).strip().upper()
        return f"{m_str}:{clean_sym}"

    async def get_quote(
        self,
        symbol: str,
        market_type: Optional[Union[MarketType, str]] = None,
    ) -> Optional[CanonicalQuote]:
        clean_sym = symbol.strip().upper()
        async with self._lock:
            if market_type is not None:
                key = self._make_key(market_type, clean_sym)
                entry = self._quotes.get(key)
            else:
                key = self._make_key(None, clean_sym)
                entry = self._quotes.get(key)
                if entry is None:
                    suffix = f":{clean_sym}"
                    for k, v in self._quotes.items():
                        if k.endswith(suffix):
                            entry = v
                            key = k
                            break

            if entry is None:
                return None
            expiry, quote = entry
            if time.monotonic() > expiry:
                del self._quotes[key]
                return None
            return quote

    async def set_quote(
        self,
        quote: CanonicalQuote,
        market_type: Optional[Union[MarketType, str]] = None,
        ttl: Optional[float] = None,
    ) -> None:
        m_type = market_type or getattr(quote, "market_type", None)
        key = self._make_key(m_type, quote.symbol)
        expiry = time.monotonic() + (ttl if ttl is not None else self._quote_ttl)
        async with self._lock:
            self._quotes[key] = (expiry, quote)

    async def get_instrument(
        self,
        symbol: str,
        market_type: Optional[Union[MarketType, str]] = None,
    ) -> Optional[Instrument]:
        clean_sym = symbol.strip().upper()
        async with self._lock:
            if market_type is not None:
                key = self._make_key(market_type, clean_sym)
                entry = self._instruments.get(key)
            else:
                key = self._make_key(None, clean_sym)
                entry = self._instruments.get(key)
                if entry is None:
                    suffix = f":{clean_sym}"
                    for k, v in self._instruments.items():
                        if k.endswith(suffix):
                            entry = v
                            key = k
                            break

            if entry is None:
                return None
            expiry, instrument = entry
            if time.monotonic() > expiry:
                del self._instruments[key]
                return None
            return instrument

    async def set_instrument(
        self,
        instrument: Instrument,
        market_type: Optional[Union[MarketType, str]] = None,
        ttl: Optional[float] = None,
    ) -> None:
        m_type = market_type or getattr(instrument, "market_type", None)
        key = self._make_key(m_type, instrument.symbol)
        expiry = time.monotonic() + (ttl if ttl is not None else self._instrument_ttl)
        async with self._lock:
            self._instruments[key] = (expiry, instrument)

    async def clear(self) -> None:
        async with self._lock:
            self._quotes.clear()
            self._instruments.clear()

