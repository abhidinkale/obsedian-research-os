from __future__ import annotations
from typing import Dict, List, Optional
from app.schemas.market import MarketType
from app.engines.market_data.providers.base import BaseMarketDataProvider
from app.engines.market_data.providers.india import IndiaMarketDataProvider
from app.engines.market_data.providers.us import USMarketDataProvider
from app.engines.market_data.providers.crypto import CryptoMarketDataProvider
from app.engines.market_data.providers.sandbox import SandboxMarketDataProvider


class MarketDataProviderRegistry:
    """
    Central registry and factory for market data providers.
    Maintains default providers per market type and allows lookup by provider name.
    """

    _providers_by_market: Dict[MarketType, BaseMarketDataProvider] = {}
    _providers_by_name: Dict[str, BaseMarketDataProvider] = {}
    _initialized: bool = False

    @classmethod
    def initialize(cls) -> None:
        """Initializes default built-in providers."""
        india = IndiaMarketDataProvider()
        us = USMarketDataProvider()
        crypto = CryptoMarketDataProvider()
        sandbox = SandboxMarketDataProvider()

        cls._providers_by_market = {
            MarketType.INDIA: india,
            MarketType.US: us,
            MarketType.CRYPTO: crypto,
        }

        cls._providers_by_name = {
            india.get_provider_name(): india,
            us.get_provider_name(): us,
            crypto.get_provider_name(): crypto,
            sandbox.get_provider_name(): sandbox,
        }
        cls._initialized = True

    @classmethod
    def register_provider(
        cls,
        provider: BaseMarketDataProvider,
        as_default_for: Optional[List[MarketType]] = None,
    ) -> None:
        """Allows registering custom or mock providers."""
        cls._providers_by_name[provider.get_provider_name()] = provider
        if as_default_for:
            for m in as_default_for:
                cls._providers_by_market[m] = provider

    @classmethod
    def get_provider_for_market(cls, market_type: MarketType) -> BaseMarketDataProvider:
        if not cls._initialized:
            cls.initialize()
        provider = cls._providers_by_market.get(market_type)
        if not provider:
            raise ValueError(f"No provider registered for market type: {market_type}")
        return provider

    @classmethod
    def get_provider_by_name(cls, name: str) -> BaseMarketDataProvider:
        if not cls._initialized:
            cls.initialize()
        provider = cls._providers_by_name.get(name)
        if not provider:
            raise ValueError(f"No provider registered with name: {name}")
        return provider

    @classmethod
    def list_providers(cls) -> List[BaseMarketDataProvider]:
        if not cls._initialized:
            cls.initialize()
        return list(cls._providers_by_name.values())
