from __future__ import annotations
import math
from typing import List, Dict, Any, Optional
from app.schemas.market_data import CanonicalBar
from app.schemas.quant import QuantSignal, SignalCategory, SignalDirection
from app.engines.quant.base import BaseFactor


class ZScoreMeanReversionFactor(BaseFactor):
    """
    Price Z-Score Mean Reversion Factor.
    Quantifies statistical distance (standard deviations) of current price from rolling mean.
    Extreme statistical deviations (Z <= -2 or Z >= +2) generate mean-reversion expectations.
    """
    def __init__(
        self,
        lookback: int = 20,
        z_threshold: float = 2.0,
    ):
        super().__init__(
            name="zscore",
            category=SignalCategory.MEAN_REVERSION,
            description=f"Price Z-Score deviation from {lookback}-period moving average with ±{z_threshold}σ thresholds.",
            params={"lookback": lookback, "z_threshold": z_threshold},
        )
        self.lookback = lookback
        self.z_threshold = z_threshold

    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        if len(bars) < self.lookback:
            return self._create_neutral_signal(
                bars,
                f"Insufficient bars for Z-Score: requires {self.lookback}, got {len(bars)}",
            )

        closes = [float(b.close) for b in bars[-self.lookback:]]
        mean = sum(closes) / self.lookback
        variance = sum((p - mean) ** 2 for p in closes) / self.lookback
        std = math.sqrt(variance) if variance > 0 else 0.0

        current_close = closes[-1]
        z_score = ((current_close - mean) / std) if std > 1e-8 else 0.0

        inputs = {
            "lookback": self.lookback,
            "z_threshold": self.z_threshold,
            "current_close": current_close,
            "rolling_mean": round(mean, 2),
            "rolling_std": round(std, 2),
            "z_score": round(z_score, 2),
        }

        if z_score <= -self.z_threshold:
            direction = SignalDirection.BULLISH
            strength = min(1.0, max(0.4, (abs(z_score) - self.z_threshold) / 1.5 + 0.4))
            explanation = (
                f"Oversold statistical anomaly: Price (${current_close:,.2f}) is {z_score:.2f} standard deviations "
                f"below its {self.lookback}-bar mean (${mean:,.2f}), signaling strong mean-reversion buying asymmetry."
            )
        elif z_score >= self.z_threshold:
            direction = SignalDirection.BEARISH
            strength = min(1.0, max(0.4, (z_score - self.z_threshold) / 1.5 + 0.4))
            explanation = (
                f"Overbought statistical anomaly: Price (${current_close:,.2f}) is {z_score:+.2f} standard deviations "
                f"above its {self.lookback}-bar mean (${mean:,.2f}), signaling extended risk and mean-reversion downward pressure."
            )
        else:
            direction = SignalDirection.NEUTRAL
            strength = 0.0
            explanation = f"Price is trading within normal statistical bounds ({z_score:+.2f}σ from mean)."

        current_bar = bars[-1]
        return QuantSignal(
            signal_name=f"zscore_{self.lookback}",
            category=self.category,
            symbol=current_bar.symbol,
            timestamp=current_bar.timestamp,
            value=round(z_score, 2),
            direction=direction,
            strength=round(strength, 3),
            inputs=inputs,
            explanation=explanation,
            metadata={"rolling_mean": round(mean, 2), "rolling_std": round(std, 2)},
        )


class BollingerPercentBFactor(BaseFactor):
    """
    Bollinger %B Factor.
    Measures relative position of price within the Bollinger Bands:
    %B < 0.0 = Piercing lower band (bullish mean reversion)
    %B > 1.0 = Piercing upper band (bearish mean reversion)
    """
    def __init__(self, period: int = 20, num_std: float = 2.0):
        super().__init__(
            name="percent_b",
            category=SignalCategory.MEAN_REVERSION,
            description=f"Bollinger %B oscillator ({period} period, ±{num_std}σ).",
            params={"period": period, "num_std": num_std},
        )
        self.period = period
        self.num_std = num_std

    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        if len(bars) < self.period:
            return self._create_neutral_signal(
                bars,
                f"Insufficient bars for %B: requires {self.period}, got {len(bars)}",
            )

        closes = [float(b.close) for b in bars[-self.period:]]
        mean = sum(closes) / self.period
        variance = sum((p - mean) ** 2 for p in closes) / self.period
        std = math.sqrt(variance)

        upper = mean + self.num_std * std
        lower = mean - self.num_std * std
        current_close = closes[-1]

        band_width = upper - lower
        pct_b = ((current_close - lower) / band_width) if band_width > 1e-8 else 0.5

        inputs = {
            "period": self.period,
            "num_std": self.num_std,
            "pct_b": round(pct_b, 3),
            "upper_band": round(upper, 2),
            "lower_band": round(lower, 2),
            "current_close": current_close,
        }

        if pct_b < 0.0:
            direction = SignalDirection.BULLISH
            strength = min(1.0, max(0.4, abs(pct_b) + 0.4))
            explanation = (
                f"Price (${current_close:,.2f}) pierced below the Lower Bollinger Band (${lower:,.2f}, %B={pct_b:.2f}), "
                f"indicating an oversold mean-reversion opportunity."
            )
        elif pct_b > 1.0:
            direction = SignalDirection.BEARISH
            strength = min(1.0, max(0.4, (pct_b - 1.0) + 0.4))
            explanation = (
                f"Price (${current_close:,.2f}) pierced above the Upper Bollinger Band (${upper:,.2f}, %B={pct_b:.2f}), "
                f"indicating overextended price action and mean-reversion exhaustion."
            )
        else:
            direction = SignalDirection.NEUTRAL
            strength = 0.0
            explanation = f"Price is comfortably contained within Bollinger envelope (%B={pct_b:.2f})."

        current_bar = bars[-1]
        return QuantSignal(
            signal_name=f"percent_b_{self.period}",
            category=self.category,
            symbol=current_bar.symbol,
            timestamp=current_bar.timestamp,
            value=round(pct_b, 3),
            direction=direction,
            strength=round(strength, 3),
            inputs=inputs,
            explanation=explanation,
            metadata={"upper_band": round(upper, 2), "lower_band": round(lower, 2)},
        )
