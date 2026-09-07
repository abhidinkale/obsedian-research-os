"""
8. Risk Engine
Enforces pre-trade and post-trade safety: max drawdown limits, VAR thresholds, and position concentration.
"""
from typing import Protocol, Tuple, Optional
from decimal import Decimal
from app.schemas.portfolio import OrderCreate

class RiskEngineProtocol(Protocol):
    async def check_order(self, order: OrderCreate) -> Tuple[bool, Optional[str]]: ...
