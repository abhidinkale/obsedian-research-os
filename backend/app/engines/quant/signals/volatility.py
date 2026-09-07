from __future__ import annotations
import math
from typing import List, Dict, Any, Optional
from app.schemas.market_data import CanonicalBar
from app.schemas.quant import QuantSignal, SignalCategory, SignalDirection
from app.engines.quant.base import BaseFactor


class ATRFactor(BaseFactor):
    """
    Average True Range (ATR) & Volatility Regime Factor.
    Measures absolute and normalized price volatility to identify volatility expansion/compression.
    """
    def __init__(self, period: int = 14):
        super().__init__(
            name="atr",
            category=SignalCategory.VOLATILITY,
            description=f"Average True Range over {period} periods with Normalized ATR %.",
            params={"period": period},
        )
        self.period = period

    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        if len(bars) < self.period + 1:
            return self._create_neutral_signal(
                bars,
                f"Insufficient bars for ATR: requires {self.period + 1}, got {len(bars)}",
            )

        tr_list = []
        for i in range(1, len(bars)):
            h = float(bars[i].high)
            l = float(bars[i].low)
            prev_c = float(bars[i - 1].close)
            tr = max(h - l, abs(h - prev_c), abs(l - prev_c))
            tr_list.append(tr)

        if len(tr_list) < self.period:
            return self._create_neutral_signal(bars, "Insufficient TR values")

        recent_tr = tr_list[-self.period:]
        atr = sum(recent_tr) / self.period
        current_close = float(bars[-1].close)
        natr_pct = (atr / current_close) * 100.0 if current_close > 0 else 0.0

        # Rolling baseline ATR to compare volatility expansion vs compression
        baseline_atr = sum(tr_list) / len(tr_list)
        vol_ratio = atr / baseline_atr if baseline_atr > 0 else 1.0

        inputs = {
            "period": self.period,
            "atr_dollars": round(atr, 2),
            "natr_pct": round(natr_pct, 2),
            "volatility_ratio": round(vol_ratio, 2),
            "current_close": current_close,
        }

        # Volatility regime interpretation
        if vol_ratio >= 1.25:
            # High volatility expansion: potential breakout or capitulation
            direction = SignalDirection.NEUTRAL
            strength = min(1.0, (vol_ratio - 1.0) / 0.5)
            explanation = (
                f"Volatility Expansion Regime: ATR (${atr:,.2f}, NATR {natr_pct:.2f}%) is elevated "
                f"({vol_ratio:.2f}x of baseline), indicating heightened market activity and wider trading swings."
            )
        elif vol_ratio <= 0.80:
            # Volatility compression: potential coiled spring / impending breakout
            direction = SignalDirection.NEUTRAL
            strength = min(1.0, (1.0 - vol_ratio) / 0.3)
            explanation = (
                f"Volatility Compression Regime: ATR (${atr:,.2f}, NATR {natr_pct:.2f}%) is compressed "
                f"({vol_ratio:.2f}x of baseline), indicating consolidation and potential coiling before a directional breakout."
            )
        else:
            direction = SignalDirection.NEUTRAL
            strength = 0.2
            explanation = f"Normal volatility regime: ATR (${atr:,.2f}, NATR {natr_pct:.2f}%) is in line with baseline."

        current_bar = bars[-1]
        return QuantSignal(
            signal_name=f"atr_{self.period}",
            category=self.category,
            symbol=current_bar.symbol,
            timestamp=current_bar.timestamp,
            value=round(natr_pct, 2),
            direction=direction,
            strength=round(strength, 3),
            inputs=inputs,
            explanation=explanation,
            metadata={"atr_absolute": round(atr, 2), "baseline_atr": round(baseline_atr, 2)},
        )


class BollingerBandsFactor(BaseFactor):
    """
    Bollinger Bands Volatility Factor.
    Calculates upper/lower standard deviation envelopes and bandwidth to detect compression squeezes.
    """
    def __init__(self, period: int = 20, num_std: float = 2.0):
        super().__init__(
            name="bollinger_bands",
            category=SignalCategory.VOLATILITY,
            description=f"Bollinger Bands ({period} period, ±{num_std} standard deviations).",
            params={"period": period, "num_std": num_std},
        )
        self.period = period
        self.num_std = num_std

    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        if len(bars) < self.period:
            return self._create_neutral_signal(
                bars,
                f"Insufficient bars for Bollinger Bands: requires {self.period}, got {len(bars)}",
            )

        closes = [float(b.close) for b in bars[-self.period:]]
        mean = sum(closes) / self.period
        variance = sum((p - mean) ** 2 for p in closes) / self.period
        std = math.sqrt(variance)

        upper = mean + self.num_std * std
        lower = mean - self.num_std * std
        bandwidth_pct = ((upper - lower) / mean) * 100.0 if mean > 0 else 0.0

        current_close = closes[-1]
        inputs = {
            "period": self.period,
            "num_std": self.num_std,
            "mid_band": round(mean, 2),
            "upper_band": round(upper, 2),
            "lower_band": round(lower, 2),
            "bandwidth_pct": round(bandwidth_pct, 2),
            "current_close": current_close,
        }

        # Volatility squeeze detection
        if bandwidth_pct < 6.0:
            direction = SignalDirection.NEUTRAL
            strength = 0.8
            explanation = (
                f"Bollinger Band Squeeze active: Bandwidth is compressed to {bandwidth_pct:.2f}%. "
                f"Coiling price consolidation typically precedes an explosive directional impulse."
            )
        else:
            direction = SignalDirection.NEUTRAL
            strength = 0.2
            explanation = (
                f"Bollinger Bands wide: Bandwidth is {bandwidth_pct:.2f}% (Upper: ${upper:,.2f}, Lower: ${lower:,.2f}). "
                f"Market is exhibiting normal to elevated dispersion."
            )

        current_bar = bars[-1]
        return QuantSignal(
            signal_name=f"bollinger_bands_{self.period}",
            category=self.category,
            symbol=current_bar.symbol,
            timestamp=current_bar.timestamp,
            value=round(bandwidth_pct, 2),
            direction=direction,
            strength=round(strength, 3),
            inputs=inputs,
            explanation=explanation,
            metadata={
                "upper_band": round(upper, 2),
                "mid_band": round(mean, 2),
                "lower_band": round(lower, 2),
            },
        )
