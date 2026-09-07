"""
4. Quant Agent
Computes technical signals, volatility regimes, momentum, and mean-reversion metrics.
"""
from typing import Protocol, Dict, Any

class QuantAgentProtocol(Protocol):
    async def compute_signals(self, symbol: str) -> Dict[str, Any]: ...
