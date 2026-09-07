from __future__ import annotations
from typing import List, Dict, Any, Optional
from app.schemas.market_data import CanonicalBar
from app.schemas.quant import QuantSignal, SignalCategory, SignalDirection
from app.engines.quant.base import BaseFactor


def calculate_ema_series(prices: List[float], period: int) -> List[float]:
    """Calculates exponential moving average series over given price list."""
    if not prices:
        return []
    multiplier = 2.0 / (period + 1.0)
    ema = [prices[0]]
    for p in prices[1:]:
        new_val = (p - ema[-1]) * multiplier + ema[-1]
        ema.append(new_val)
    return ema


class SMATrendFactor(BaseFactor):
    """
    Moving Average Trend Alignment Factor.
    Evaluates stacked hierarchy between price, fast SMA, and slow SMA to identify trend structure.
    """
    def __init__(
        self,
        fast_period: int = 20,
        slow_period: int = 50,
    ):
        super().__init__(
            name="sma_trend",
            category=SignalCategory.TREND,
            description=f"Dual SMA Trend Alignment ({fast_period} fast vs {slow_period} slow).",
            params={"fast_period": fast_period, "slow_period": slow_period},
        )
        self.fast_period = fast_period
        self.slow_period = slow_period

    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        if len(bars) < self.slow_period:
            return self._create_neutral_signal(
                bars,
                f"Insufficient bars for {self.slow_period}-period SMA trend: requires {self.slow_period}, got {len(bars)}",
            )

        closes = [float(b.close) for b in bars]
        current_close = closes[-1]
        fast_sma = sum(closes[-self.fast_period:]) / self.fast_period
        slow_sma = sum(closes[-self.slow_period:]) / self.slow_period

        inputs = {
            "fast_period": self.fast_period,
            "slow_period": self.slow_period,
            "current_close": current_close,
            "fast_sma": round(fast_sma, 2),
            "slow_sma": round(slow_sma, 2),
        }

        diff_pct = ((fast_sma - slow_sma) / slow_sma) * 100.0 if slow_sma > 0 else 0.0

        if current_close >= fast_sma > slow_sma:
            direction = SignalDirection.BULLISH
            strength = min(1.0, max(0.4, abs(diff_pct) / 5.0))
            explanation = (
                f"Bullish trend structure: Price (${current_close:,.2f}) > Fast SMA (${fast_sma:,.2f}) > Slow SMA (${slow_sma:,.2f}). "
                f"Moving averages are expanding upward by {diff_pct:+.2f}%."
            )
        elif current_close <= fast_sma < slow_sma:
            direction = SignalDirection.BEARISH
            strength = min(1.0, max(0.4, abs(diff_pct) / 5.0))
            explanation = (
                f"Bearish trend structure: Price (${current_close:,.2f}) < Fast SMA (${fast_sma:,.2f}) < Slow SMA (${slow_sma:,.2f}). "
                f"Moving averages are expanding downward by {diff_pct:+.2f}%."
            )
        elif fast_sma > slow_sma and current_close < fast_sma:
            direction = SignalDirection.NEUTRAL
            strength = 0.2
            explanation = (
                f"Macro uptrend intact (Fast SMA > Slow SMA), but short-term pullback under Fast SMA (${current_close:,.2f} < ${fast_sma:,.2f})."
            )
        else:
            direction = SignalDirection.NEUTRAL
            strength = 0.2
            explanation = (
                f"Macro downtrend intact (Fast SMA < Slow SMA), but short-term bounce above Fast SMA (${current_close:,.2f} > ${fast_sma:,.2f})."
            )

        current_bar = bars[-1]
        return QuantSignal(
            signal_name=f"sma_trend_{self.fast_period}_{self.slow_period}",
            category=self.category,
            symbol=current_bar.symbol,
            timestamp=current_bar.timestamp,
            value=round(diff_pct, 2),
            direction=direction,
            strength=round(strength, 3),
            inputs=inputs,
            explanation=explanation,
            metadata={"fast_sma": round(fast_sma, 2), "slow_sma": round(slow_sma, 2)},
        )


class MACDFactor(BaseFactor):
    """
    Moving Average Convergence Divergence (MACD) Trend Factor.
    Computes MACD line, signal line, and histogram momentum.
    """
    def __init__(
        self,
        fast_period: int = 12,
        slow_period: int = 26,
        signal_period: int = 9,
    ):
        super().__init__(
            name="macd",
            category=SignalCategory.TREND,
            description=f"MACD Trend Indicator ({fast_period}/{slow_period}/{signal_period}).",
            params={
                "fast_period": fast_period,
                "slow_period": slow_period,
                "signal_period": signal_period,
            },
        )
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.signal_period = signal_period

    def compute(self, bars: List[CanonicalBar]) -> QuantSignal:
        min_bars = self.slow_period + self.signal_period
        if len(bars) < min_bars:
            return self._create_neutral_signal(
                bars,
                f"Insufficient bars for MACD: requires {min_bars}, got {len(bars)}",
            )

        closes = [float(b.close) for b in bars]
        ema_fast = calculate_ema_series(closes, self.fast_period)
        ema_slow = calculate_ema_series(closes, self.slow_period)

        macd_series = [f - s for f, s in zip(ema_fast, ema_slow)]
        signal_series = calculate_ema_series(macd_series, self.signal_period)

        current_macd = macd_series[-1]
        current_signal = signal_series[-1]
        histogram = current_macd - current_signal

        prev_hist = (macd_series[-2] - signal_series[-2]) if len(macd_series) >= 2 else 0.0

        current_bar = bars[-1]
        inputs = {
            "fast_period": self.fast_period,
            "slow_period": self.slow_period,
            "signal_period": self.signal_period,
            "macd_line": round(current_macd, 2),
            "signal_line": round(current_signal, 2),
            "histogram": round(histogram, 2),
        }

        # Directional classification
        if histogram > 0:
            direction = SignalDirection.BULLISH
            strength = 0.8 if histogram > prev_hist else 0.5
            momentum_state = "accelerating" if histogram > prev_hist else "decelerating"
            explanation = (
                f"MACD line ({current_macd:.2f}) is above Signal line ({current_signal:.2f}) with {momentum_state} "
                f"positive histogram ({histogram:+.2f}), indicating bullish trend momentum."
            )
        elif histogram < 0:
            direction = SignalDirection.BEARISH
            strength = 0.8 if histogram < prev_hist else 0.5
            momentum_state = "accelerating" if histogram < prev_hist else "decelerating"
            explanation = (
                f"MACD line ({current_macd:.2f}) is below Signal line ({current_signal:.2f}) with {momentum_state} "
                f"negative histogram ({histogram:+.2f}), indicating bearish trend momentum."
            )
        else:
            direction = SignalDirection.NEUTRAL
            strength = 0.0
            explanation = "MACD line and Signal line are convergent at zero line."

        return QuantSignal(
            signal_name="macd",
            category=self.category,
            symbol=current_bar.symbol,
            timestamp=current_bar.timestamp,
            value=round(histogram, 2),
            direction=direction,
            strength=round(strength, 3),
            inputs=inputs,
            explanation=explanation,
            metadata={
                "macd_line": round(current_macd, 2),
                "signal_line": round(current_signal, 2),
                "histogram": round(histogram, 2),
            },
        )
