from __future__ import annotations
import pytz
from datetime import datetime, time, timezone
from decimal import Decimal
from typing import Dict, Any, Optional, List
from app.adapters.base import BaseMarketAdapter
from app.schemas.market import MarketType


class IndiaMarketAdapter(BaseMarketAdapter):
    """
    Market adapter for Indian Equities (NSE / BSE).
    Operates in Asia/Kolkata (IST), Monday to Friday 09:15 to 15:30 IST.
    Base currency: INR.
    Tick size: 0.05 INR for equities.
    """

    TIMEZONE = pytz.timezone("Asia/Kolkata")
    MARKET_OPEN = time(9, 15)
    MARKET_CLOSE = time(15, 30)
    MIN_TICK = Decimal("0.05")

    def get_market_type(self) -> MarketType:
        return MarketType.INDIA

    def get_display_name(self) -> str:
        return "Indian Equities (NSE / BSE)"

    def get_base_currency(self) -> str:
        return "INR"

    def get_supported_exchanges(self) -> List[str]:
        return ["NSE", "BSE"]

    def get_features(self) -> List[str]:
        return ["Equities", "Sector Indices", "Circuit Limits", "Delivery & Intraday"]

    def get_trading_hours_description(self) -> str:
        return "09:15 - 15:30 IST (Mon-Fri). Weekends and NSE national holidays closed."

    def _get_localized_time(self, dt: Optional[datetime] = None) -> datetime:
        if dt is None:
            dt = datetime.now(timezone.utc)
        if dt.tzinfo is None:
            dt = pytz.utc.localize(dt)
        return dt.astimezone(self.TIMEZONE)

    def is_market_open(self, dt: Optional[datetime] = None) -> bool:
        local_dt = self._get_localized_time(dt)
        # Weekends closed
        if local_dt.weekday() >= 5:
            return False
        current_t = local_dt.time()
        return self.MARKET_OPEN <= current_t <= self.MARKET_CLOSE

    def get_current_session(self, dt: Optional[datetime] = None) -> str:
        local_dt = self._get_localized_time(dt)
        if local_dt.weekday() >= 5:
            return "WEEKEND_CLOSED"
        current_t = local_dt.time()
        if time(9, 0) <= current_t < self.MARKET_OPEN:
            return "PRE_MARKET"
        elif self.MARKET_OPEN <= current_t <= self.MARKET_CLOSE:
            return "REGULAR_HOURS"
        elif self.MARKET_CLOSE < current_t <= time(16, 0):
            return "POST_MARKET"
        else:
            return "CLOSED"

    def normalize_symbol(self, raw_symbol: str) -> str:
        clean = raw_symbol.strip().upper()
        if clean.endswith(".NS") or clean.endswith(".BO"):
            return clean
        # Default suffix to NSE
        return f"{clean}.NS"

    def validate_order_params(
        self, symbol: str, quantity: Decimal, price: Optional[Decimal] = None
    ) -> Dict[str, Any]:
        errors = []
        if quantity <= 0:
            errors.append("Quantity must be positive.")
        if quantity % Decimal("1") != 0:
            errors.append("Indian equities require integer whole share quantities.")
        if price is not None:
            if price <= 0:
                errors.append("Price must be greater than zero.")
            # Verify tick size (0.05 INR)
            remainder = price % self.MIN_TICK
            if remainder != Decimal("0"):
                errors.append(f"Price must be a multiple of tick size ({self.MIN_TICK} INR).")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "normalized_symbol": self.normalize_symbol(symbol),
            "currency": self.get_base_currency(),
        }
