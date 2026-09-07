from __future__ import annotations
from typing import List, Dict, Any, Optional
from decimal import Decimal
from app.schemas.market_data import CanonicalBar
from app.schemas.quant import QuantSignal, SignalCategory, SignalDirection
from app.engines.quant.base import BaseFactor


class RSIFactor(BaseFactor):
    """
    Relative Strength Index (RSI) Factor.
    Measures speed and change of price movements to identify overbought or oversold regimes.
    """
    def __init__(
        self,
        period: int = 14,
        oversold: float = 30.0,
        overbought: float = 70.0,
    ):
        super().__init__(
            name="rsi",
            category=SignalCategory.MOMENTUM,
            description=f"Relative Strength Index over {period} periods with {oversold}/{overbought} thresholds.",
            params={"period": period, "oversold": oversold, "overbought": overbought},
        )
        self.period = period
        self.oversold = oversold
        self.overbought = overbought

    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        if len(bars) < self.period + 1:
            return self._create_neutral_signal(
                bars,
                f"Insufficient bars for {self.period}-period RSI: requires {self.period + 1}, got {len(bars)}",
            )

        closes = [float(b.close) for b in bars[-(self.period + 1):]]
        changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]

        gains = [c if c > 0 else 0.0 for c in changes]
        losses = [-c if c < 0 else 0.0 for c in changes]

        avg_gain = sum(gains) / self.period
        avg_loss = sum(losses) / self.period

        if avg_loss == 0.0:
            rsi = 100.0
        elif avg_gain == 0.0:
            rsi = 0.0
        else:
            rs = avg_gain / avg_loss
            rsi = 100.0 - (100.0 / (1.0 + rs))

        current_bar = bars[-1]
        inputs = {
            "period": self.period,
            "current_close": float(current_bar.close),
            "oversold_threshold": self.oversold,
            "overbought_threshold": self.overbought,
        }

        if rsi <= self.oversold:
            strength = min(1.0, max(0.2, (self.oversold - rsi) / self.oversold + 0.2))
            direction = SignalDirection.BULLISH
            explanation = f"RSI is deeply oversold at {rsi:.1f} (below threshold {self.oversold:.1f}), indicating potential mean-reversion buying pressure."
        elif rsi >= self.overbought:
            strength = min(1.0, max(0.2, (rsi - self.overbought) / (100.0 - self.overbought) + 0.2))
            direction = SignalDirection.BEARISH
            explanation = f"RSI is heavily overbought at {rsi:.1f} (above threshold {self.overbought:.1f}), signaling exhaustion and downside risk."
        else:
            strength = 0.0
            direction = SignalDirection.NEUTRAL
            explanation = f"RSI is {rsi:.1f}, sitting within balanced equilibrium bounds [{self.oversold:.1f}, {self.overbought:.1f}]."

        return QuantSignal(
            signal_name=f"rsi_{self.period}",
            category=self.category,
            symbol=current_bar.symbol,
            timestamp=current_bar.timestamp,
            value=round(rsi, 2),
            direction=direction,
            strength=round(strength, 3),
            inputs=inputs,
            explanation=explanation,
            metadata={"avg_gain": round(avg_gain, 4), "avg_loss": round(avg_loss, 4)},
        )


class ROCFactor(BaseFactor):
    """
    Rate of Change (ROC) Momentum Factor.
    Calculates percentage velocity of price changes over a specified lookback window.
    """
    def __init__(
        self,
        period: int = 14,
        threshold_pct: float = 3.0,
    ):
        super().__init__(
            name="roc",
            category=SignalCategory.MOMENTUM,
            description=f"Rate of change momentum over {period} periods with ±{threshold_pct}% threshold.",
            params={"period": period, "threshold_pct": threshold_pct},
        )
        self.period = period
        self.threshold_pct = threshold_pct

    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        if len(bars) < self.period + 1:
            return self._create_neutral_signal(
                bars,
                f"Insufficient bars for {self.period}-period ROC: requires {self.period + 1}, got {len(bars)}",
            )

        current_close = float(bars[-1].close)
        past_close = float(bars[-(self.period + 1)].close)

        if past_close <= 0.0:
            return self._create_neutral_signal(bars, "Past price <= 0.0")

        roc_pct = ((current_close - past_close) / past_close) * 100.0
        current_bar = bars[-1]

        inputs = {
            "period": self.period,
            "current_close": current_close,
            "past_close": past_close,
            "threshold_pct": self.threshold_pct,
        }

        if roc_pct >= self.threshold_pct:
            direction = SignalDirection.BULLISH
            strength = min(1.0, max(0.2, roc_pct / (self.threshold_pct * 3.0)))
            explanation = f"Strong upward velocity: price expanded {roc_pct:+.2f}% over the last {self.period} bars, confirming bullish momentum."
        elif roc_pct <= -self.threshold_pct:
            direction = SignalDirection.BEARISH
            strength = min(1.0, max(0.2, abs(roc_pct) / (self.threshold_pct * 3.0)))
            explanation = f"Sharp downward momentum: price contracted {roc_pct:+.2f}% over the last {self.period} bars, confirming bearish pressure."
        else:
            direction = SignalDirection.NEUTRAL
            strength = 0.0
            explanation = f"Moderate price change of {roc_pct:+.2f}% is within neutral noise band (±{self.threshold_pct}%)."

        return QuantSignal(
            signal_name=f"roc_{self.period}",
            category=self.category,
            symbol=current_bar.symbol,
            timestamp=current_bar.timestamp,
            value=round(roc_pct, 2),
            direction=direction,
            strength=round(strength, 3),
            inputs=inputs,
            explanation=explanation,
            metadata={"delta_dollars": round(current_close - past_close, 2)},
        )
