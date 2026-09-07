from __future__ import annotations
from typing import Optional, Dict, Any


class MarketDataProviderError(Exception):
    """Base exception for all market data provider errors."""

    def __init__(self, message: str, provider: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(f"[{provider}] {message}")
        self.provider = provider
        self.details = details or {}


class ProviderTimeoutError(MarketDataProviderError):
    """Raised when an external market data provider request times out."""
    pass


class ProviderRateLimitError(MarketDataProviderError):
    """Raised when request weight or rate limits are exceeded (HTTP 429)."""

    def __init__(
        self,
        message: str,
        provider: str,
        retry_after: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message, provider, details)
        self.retry_after = retry_after


class ProviderSymbolNotFoundError(MarketDataProviderError):
    """Raised when the requested symbol is not recognized or tradable on the exchange."""

    def __init__(self, symbol: str, provider: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(f"Symbol '{symbol}' not found or unavailable on exchange", provider, details)
        self.symbol = symbol


class ProviderNetworkError(MarketDataProviderError):
    """Raised when a network transport, DNS, or socket connection error occurs."""
    pass


class ProviderResponseError(MarketDataProviderError):
    """Raised when the provider returns a malformed or unexpected response structure."""
    pass


class ProviderAuthenticationError(MarketDataProviderError):
    """Raised when credentials are invalid or rejected (HTTP 401/403)."""
    pass


class MarketDataPersistenceError(Exception):
    """Raised when database persistence of market data fails."""
    pass
