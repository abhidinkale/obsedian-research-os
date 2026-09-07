from __future__ import annotations
from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal
from typing import Dict, Any, Optional, List
from app.schemas.market import MarketType, MarketAdapterInfo, Instrument


class BaseMarketAdapter(ABC):
    """
    Abstract Contract for all market adapters.
    Ensures that market specifics (trading sessions, currencies, lot sizes, tick sizes)
    remain completely isolated from research and trading agents.
    """

    @abstractmethod
    def get_market_type(self) -> MarketType:
        """Returns the market classification (INDIA, US, CRYPTO)."""
        pass

    @abstractmethod
    def get_display_name(self) -> str:
        """Human-readable market name."""
        pass

    @abstractmethod
    def get_base_currency(self) -> str:
        """Standard settlement currency (e.g., INR, USD, USDT)."""
        pass

    @abstractmethod
    def is_market_open(self, dt: Optional[datetime] = None) -> bool:
        """Checks if the exchange is open for live paper order execution."""
        pass

    @abstractmethod
    def get_current_session(self, dt: Optional[datetime] = None) -> str:
        """Returns the current market session status."""
        pass

    @abstractmethod
    def get_trading_hours_description(self) -> str:
        """Textual description of trading hours and timezones."""
        pass

    @abstractmethod
    def get_supported_exchanges(self) -> List[str]:
        """List of underlying exchanges or platforms supported."""
        pass

    @abstractmethod
    def get_features(self) -> List[str]:
        """Key capabilities supported for this market."""
        pass

    @abstractmethod
    def validate_order_params(
        self, symbol: str, quantity: Decimal, price: Optional[Decimal] = None
    ) -> Dict[str, Any]:
        """
        Validates order quantity, lot size, and tick increments according to
        market-specific trading rules.
        """
        pass

    @abstractmethod
    def normalize_symbol(self, raw_symbol: str) -> str:
        """Normalizes symbol to standard internal convention."""
        pass

    def get_info(self, dt: Optional[datetime] = None) -> MarketAdapterInfo:
        """Generates standard MarketAdapterInfo metadata."""
        return MarketAdapterInfo(
            market_type=self.get_market_type(),
            display_name=self.get_display_name(),
            base_currency=self.get_base_currency(),
            is_open=self.is_market_open(dt),
            current_session=self.get_current_session(dt),
            trading_hours_description=self.get_trading_hours_description(),
            features=self.get_features(),
            exchange_identifiers=self.get_supported_exchanges(),
        )
