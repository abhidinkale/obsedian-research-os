from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from typing import Dict, Any, Optional, List
from app.adapters.base import BaseMarketAdapter
from app.schemas.market import MarketType


class CryptoMarketAdapter(BaseMarketAdapter):
    """
    Market adapter for 24/7 Digital Assets (Spot & Perpetuals).
    Continuous continuous trading with no closing hours or holiday pauses.
    Supports high decimal precision (fractional satoshis).
    """

    def get_market_type(self) -> MarketType:
        return MarketType.CRYPTO

    def get_display_name(self) -> str:
        return "Global Crypto (24/7/365 Continuous)"

    def get_base_currency(self) -> str:
        return "USDT"

    def get_supported_exchanges(self) -> List[str]:
        return ["Binance", "Coinbase", "Kraken", "OKX", "DEX"]

    def get_features(self) -> List[str]:
        return ["24/7 Continuous", "Fractional Precision (1e-8)", "Spot & Perps", "On-Chain"]

    def get_trading_hours_description(self) -> str:
        return "24/7/365 Continuous trading. Never closes."

    def is_market_open(self, dt: Optional[datetime] = None) -> bool:
        # Crypto markets never close
        return True

    def get_current_session(self, dt: Optional[datetime] = None) -> str:
        return "CONTINUOUS_24_7"

    def normalize_symbol(self, raw_symbol: str) -> str:
        clean = raw_symbol.strip().upper()
        # Ensure pairing notation e.g., BTC/USDT or BTCUSDT
        if "/" not in clean and clean.endswith("USDT"):
            return f"{clean[:-4]}/USDT"
        return clean

    def validate_order_params(
        self, symbol: str, quantity: Decimal, price: Optional[Decimal] = None
    ) -> Dict[str, Any]:
        errors = []
        if quantity <= Decimal("0"):
            errors.append("Quantity must be greater than zero.")
        if price is not None and price <= Decimal("0"):
            errors.append("Price must be greater than zero.")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "normalized_symbol": self.normalize_symbol(symbol),
            "currency": self.get_base_currency(),
        }
