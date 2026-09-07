from __future__ import annotations
from typing import List, Dict, Any, Optional
from app.schemas.market_data import CanonicalBar
from app.schemas.quant import QuantSignal, SignalCategory, SignalDirection
from app.engines.quant.base import BaseFactor


class VolumeSurgeFactor(BaseFactor):
    """
    Volume Surge & Conviction Factor.
    Compares current bar trading volume against rolling baseline volume
    and pairs volume spikes with price action direction.
    """
    def __init__(
        self,
        lookback: int = 20,
        surge_multiplier: float = 1.5,
    ):
        super().__init__(
            name="volume_surge",
            category=SignalCategory.VOLUME,
            description=f"Volume Surge detection comparing current volume against {lookback}-bar baseline (>= {surge_multiplier}x).",
            params={"lookback": lookback, "surge_multiplier": surge_multiplier},
        )
        self.lookback = lookback
        self.surge_multiplier = surge_multiplier

    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        if len(bars) < self.lookback + 1:
            return self._create_neutral_signal(
                bars,
                f"Insufficient bars for Volume Surge: requires {self.lookback + 1}, got {len(bars)}",
            )

        volumes = [float(b.volume) for b in bars[-(self.lookback + 1):-1]]
        avg_volume = sum(volumes) / len(volumes) if volumes else 1.0
        current_volume = float(bars[-1].volume)
        current_bar = bars[-1]

        volume_ratio = current_volume / avg_volume if avg_volume > 0 else 1.0

        is_green = current_bar.close >= current_bar.open
        price_change_pct = ((float(current_bar.close) - float(current_bar.open)) / float(current_bar.open)) * 100.0 if float(current_bar.open) > 0 else 0.0

        inputs = {
            "lookback": self.lookback,
            "current_volume": round(current_volume, 2),
            "avg_volume": round(avg_volume, 2),
            "volume_ratio": round(volume_ratio, 2),
            "price_change_pct": round(price_change_pct, 2),
            "surge_multiplier": self.surge_multiplier,
        }

        if volume_ratio >= self.surge_multiplier:
            strength = min(1.0, max(0.4, (volume_ratio - 1.0) / 2.0))
            if is_green:
                direction = SignalDirection.BULLISH
                explanation = (
                    f"Institutional Accumulation Surge: Volume spiked to {volume_ratio:.2f}x of the {self.lookback}-bar average "
                    f"on an upward close ({price_change_pct:+.2f}%), indicating aggressive demand."
                )
            else:
                direction = SignalDirection.BEARISH
                explanation = (
                    f"Heavy Distribution Liquidation: Volume spiked to {volume_ratio:.2f}x of the {self.lookback}-bar average "
                    f"on a downward close ({price_change_pct:+.2f}%), signaling aggressive institutional selling."
                )
        else:
            direction = SignalDirection.NEUTRAL
            strength = 0.0
            explanation = (
                f"Normal trading volume: Volume ratio is {volume_ratio:.2f}x of baseline, "
                f"below surge threshold of {self.surge_multiplier:.1f}x."
            )

        return QuantSignal(
            signal_name=f"volume_surge_{self.lookback}",
            category=self.category,
            symbol=current_bar.symbol,
            timestamp=current_bar.timestamp,
            value=round(volume_ratio, 2),
            direction=direction,
            strength=round(strength, 3),
            inputs=inputs,
            explanation=explanation,
            metadata={"current_volume": round(current_volume, 2), "avg_volume": round(avg_volume, 2)},
        )


class OBVFactor(BaseFactor):
    """
    On-Balance Volume (OBV) Trend Factor.
    Tracks cumulative volume flow and evaluates whether volume is leading price direction.
    """
    def __init__(self, lookback: int = 14):
        super().__init__(
            name="obv",
            category=SignalCategory.VOLUME,
            description=f"On-Balance Volume trend slope over {lookback} periods.",
            params={"lookback": lookback},
        )
        self.lookback = lookback

    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        if len(bars) < self.lookback + 1:
            return self._create_neutral_signal(
                bars,
                f"Insufficient bars for OBV: requires {self.lookback + 1}, got {len(bars)}",
            )

        obv = 0.0
        obv_series = []
        for i in range(1, len(bars)):
            prev_close = float(bars[i - 1].close)
            curr_close = float(bars[i].close)
            curr_vol = float(bars[i].volume)

            if curr_close > prev_close:
                obv += curr_vol
            elif curr_close < prev_close:
                obv -= curr_vol
            obv_series.append(obv)

        recent_obv = obv_series[-self.lookback:]
        obv_start = recent_obv[0]
        obv_end = recent_obv[-1]
        obv_delta = obv_end - obv_start

        current_bar = bars[-1]
        inputs = {
            "lookback": self.lookback,
            "obv_start": round(obv_start, 2),
            "obv_end": round(obv_end, 2),
            "obv_delta": round(obv_delta, 2),
        }

        # Check OBV trend
        if obv_delta > 0:
            direction = SignalDirection.BULLISH
            strength = 0.6
            explanation = f"OBV trend is expanding upward (+{obv_delta:,.0f} units over {self.lookback} bars), reflecting steady net volume accumulation."
        elif obv_delta < 0:
            direction = SignalDirection.BEARISH
            strength = 0.6
            explanation = f"OBV trend is contracting downward ({obv_delta:,.0f} units over {self.lookback} bars), reflecting steady net volume distribution."
        else:
            direction = SignalDirection.NEUTRAL
            strength = 0.0
            explanation = "OBV trend is flat across the lookback period."

        return QuantSignal(
            signal_name=f"obv_{self.lookback}",
            category=self.category,
            symbol=current_bar.symbol,
            timestamp=current_bar.timestamp,
            value=round(obv_delta, 2),
            direction=direction,
            strength=round(strength, 3),
            inputs=inputs,
            explanation=explanation,
            metadata={"current_obv": round(obv_end, 2)},
        )
