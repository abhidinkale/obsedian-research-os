from __future__ import annotations
from typing import Dict, List, Optional
from app.adapters.base import BaseMarketAdapter
from app.adapters.india.adapter import IndiaMarketAdapter
from app.adapters.us.adapter import USMarketAdapter
from app.adapters.crypto.adapter import CryptoMarketAdapter
from app.schemas.market import MarketType, MarketAdapterInfo


class MarketAdapterRegistry:
    """
    Central registry that resolves market-specific adapters.
    Ensures research agents and execution engines instantiate adapters
    without hardcoding exchange implementations.
    """

    _adapters: Dict[MarketType, BaseMarketAdapter] = {}

    @classmethod
    def initialize(cls) -> None:
        """Register the built-in market adapters."""
        cls._adapters = {
            MarketType.INDIA: IndiaMarketAdapter(),
            MarketType.US: USMarketAdapter(),
            MarketType.CRYPTO: CryptoMarketAdapter(),
        }

    @classmethod
    def get_adapter(cls, market_type: MarketType) -> BaseMarketAdapter:
        if not cls._adapters:
            cls.initialize()
        adapter = cls._adapters.get(market_type)
        if not adapter:
            raise ValueError(f"No adapter registered for market type: {market_type}")
        return adapter

    @classmethod
    def list_adapters(cls) -> List[BaseMarketAdapter]:
        if not cls._adapters:
            cls.initialize()
        return list(cls._adapters.values())

    @classmethod
    def get_all_market_info(cls) -> List[MarketAdapterInfo]:
        return [adapter.get_info() for adapter in cls.list_adapters()]
