from __future__ import annotations
import pytz
from datetime import datetime, time, timezone
from decimal import Decimal
from typing import Dict, Any, Optional, List
from app.adapters.base import BaseMarketAdapter
from app.schemas.market import MarketType


class USMarketAdapter(BaseMarketAdapter):
    """
    Market adapter for US Equities (NYSE / NASDAQ).
    Operates in America/New_York (US Eastern Time), Monday to Friday 09:30 to 16:00 ET.
    Base currency: USD.
    Tick size: 0.01 USD. Fractional shares allowed in paper mode.
    """

    TIMEZONE = pytz.timezone("America/New_York")
    REGULAR_OPEN = time(9, 30)
    REGULAR_CLOSE = time(16, 0)
    PRE_OPEN = time(4, 0)
    POST_CLOSE = time(20, 0)
    MIN_TICK = Decimal("0.01")

    def get_market_type(self) -> MarketType:
        return MarketType.US

    def get_display_name(self) -> str:
        return "US Equities (NYSE / NASDAQ)"

    def get_base_currency(self) -> str:
        return "USD"

    def get_supported_exchanges(self) -> List[str]:
        return ["NYSE", "NASDAQ", "AMEX"]

    def get_features(self) -> List[str]:
        return ["Equities", "ETFs", "Fractional Shares", "Extended Hours"]

    def get_trading_hours_description(self) -> str:
        return "09:30 - 16:00 ET (Mon-Fri). Extended: 04:00 - 20:00 ET."

    def _get_localized_time(self, dt: Optional[datetime] = None) -> datetime:
        if dt is None:
            dt = datetime.now(timezone.utc)
        if dt.tzinfo is None:
            dt = pytz.utc.localize(dt)
        return dt.astimezone(self.TIMEZONE)

    def is_market_open(self, dt: Optional[datetime] = None) -> bool:
        local_dt = self._get_localized_time(dt)
        if local_dt.weekday() >= 5:
            return False
        current_t = local_dt.time()
        return self.REGULAR_OPEN <= current_t <= self.REGULAR_CLOSE

    def get_current_session(self, dt: Optional[datetime] = None) -> str:
        local_dt = self._get_localized_time(dt)
        if local_dt.weekday() >= 5:
            return "WEEKEND_CLOSED"
        current_t = local_dt.time()
        if self.PRE_OPEN <= current_t < self.REGULAR_OPEN:
            return "PRE_MARKET"
        elif self.REGULAR_OPEN <= current_t <= self.REGULAR_CLOSE:
            return "REGULAR_HOURS"
        elif self.REGULAR_CLOSE < current_t <= self.POST_CLOSE:
            return "AFTER_HOURS"
        else:
            return "CLOSED"

    def normalize_symbol(self, raw_symbol: str) -> str:
        return raw_symbol.strip().upper()

    def validate_order_params(
        self, symbol: str, quantity: Decimal, price: Optional[Decimal] = None
    ) -> Dict[str, Any]:
        errors = []
        if quantity <= Decimal("0"):
            errors.append("Quantity must be positive.")
        if price is not None:
            if price <= Decimal("0"):
                errors.append("Price must be greater than zero.")
            # Check penny tick size
            remainder = price % self.MIN_TICK
            if remainder != Decimal("0"):
                errors.append(f"Price must be aligned with tick size ({self.MIN_TICK} USD).")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "normalized_symbol": self.normalize_symbol(symbol),
            "currency": self.get_base_currency(),
        }
