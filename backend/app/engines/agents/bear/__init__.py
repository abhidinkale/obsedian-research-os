"""
6. Bear Agent
Dissects risks, forensic accounting red flags, competitive encroachment, and multiple compression.
"""
from typing import Protocol, Dict, Any

class BearAgentProtocol(Protocol):
    async def generate_bear_case(self, symbol: str) -> Dict[str, Any]: ...
