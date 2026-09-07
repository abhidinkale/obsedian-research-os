"""
5. Bull Agent
Champions long-side upside, growth acceleration, optionality, and catalyst dynamics.
"""
from typing import Protocol, Dict, Any

class BullAgentProtocol(Protocol):
    async def generate_bull_case(self, symbol: str) -> Dict[str, Any]: ...
