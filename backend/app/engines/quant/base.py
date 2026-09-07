from __future__ import annotations
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from app.schemas.market_data import CanonicalBar
from app.schemas.quant import QuantSignal, SignalCategory, SignalDirection


class BaseFactor(ABC):
    """
    Abstract base class for all deterministic, explainable quantitative factors.
    Each factor evaluates an array of CanonicalBars up to timestamp t and emits
    a normalized, auditable QuantSignal with full parameter and rationale provenance.
    """
    def __init__(
        self,
        name: str,
        category: SignalCategory,
        description: str,
        params: Optional[Dict[str, Any]] = None,
    ):
        self.name = name
        self.category = category
        self.description = description
        self.params = params or {}

    @abstractmethod
    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        """
        Computes the factor signal given historical bars strictly up to decision time t.
        Must NEVER access bars past bars[-1].
        """
        pass

    def _create_neutral_signal(
        self,
        bars: List[CanonicalBar],
        explanation: str,
        value: float = 0.0,
    ) -> QuantSignal:
        """Helper to return a clean neutral signal when history is insufficient or conditions are flat."""
        symbol = bars[-1].symbol if bars else "UNKNOWN"
        timestamp = bars[-1].timestamp if bars else None
        return QuantSignal(
            signal_name=self.name,
            category=self.category,
            symbol=symbol,
            timestamp=timestamp,
            value=value,
            direction=SignalDirection.NEUTRAL,
            strength=0.0,
            inputs=dict(self.params),
            explanation=explanation,
            metadata={"status": "insufficient_history_or_neutral"},
        )
