from __future__ import annotations
from typing import List, Dict, Any, Optional
from datetime import datetime
from app.schemas.market_data import CanonicalBar
from app.schemas.quant import (
    QuantSignal,
    SignalBatch,
    SignalDirection,
    SignalCategory,
    FactorMetadata,
)
from app.engines.quant.base import BaseFactor
from app.engines.quant.signals.momentum import RSIFactor, ROCFactor
from app.engines.quant.signals.trend import SMATrendFactor, MACDFactor
from app.engines.quant.signals.volatility import ATRFactor, BollingerBandsFactor
from app.engines.quant.signals.volume import VolumeSurgeFactor, OBVFactor
from app.engines.quant.signals.mean_reversion import ZScoreMeanReversionFactor, BollingerPercentBFactor


class QuantSignalEngine:
    """
    Core Quantitative Signal Engine.
    Executes an ensemble of explainable, deterministic technical and statistical factors
    strictly without look-ahead bias, producing actionable signals and composite scores.
    """
    CATEGORY_WEIGHTS: Dict[SignalCategory, float] = {
        SignalCategory.TREND: 0.30,
        SignalCategory.MOMENTUM: 0.25,
        SignalCategory.MEAN_REVERSION: 0.20,
        SignalCategory.VOLUME: 0.15,
        SignalCategory.VOLATILITY: 0.10,
    }

    def __init__(self):
        self._factors: Dict[str, BaseFactor] = {}
        self._register_default_factors()

    def _register_default_factors(self) -> None:
        """Initializes standard suite of 10 robust quantitative factors across 5 categories."""
        defaults = [
            RSIFactor(period=14, oversold=30.0, overbought=70.0),
            ROCFactor(period=14, threshold_pct=3.0),
            SMATrendFactor(fast_period=20, slow_period=50),
            MACDFactor(fast_period=12, slow_period=26, signal_period=9),
            ATRFactor(period=14),
            BollingerBandsFactor(period=20, num_std=2.0),
            VolumeSurgeFactor(lookback=20, surge_multiplier=1.5),
            OBVFactor(lookback=14),
            ZScoreMeanReversionFactor(lookback=20, z_threshold=2.0),
            BollingerPercentBFactor(period=20, num_std=2.0),
        ]
        for factor in defaults:
            self.register_factor(factor)

    def register_factor(self, factor: BaseFactor) -> None:
        self._factors[factor.name.lower()] = factor

    def get_factor(self, name: str) -> Optional[BaseFactor]:
        return self._factors.get(name.lower())

    def list_factors(self) -> List[FactorMetadata]:
        return [
            FactorMetadata(
                name=f.name,
                category=f.category,
                description=f.description,
                parameters=f.params,
            )
            for f in self._factors.values()
        ]

    def compute_signals(
        self,
        symbol: str,
        bars: List[CanonicalBar],
        factors: Optional[List[str]] = None,
    ) -> SignalBatch:
        """
        Computes all selected factors for the given symbol using historical bars strictly up to bars[-1].
        """
        if not bars:
            raise ValueError(f"Cannot compute signals for {symbol}: historical bars list is empty.")

        target_factors: List[BaseFactor] = []
        if factors:
            for f_name in factors:
                factor = self.get_factor(f_name)
                if factor:
                    target_factors.append(factor)
                else:
                    raise ValueError(f"Factor '{f_name}' not registered in QuantSignalEngine. Available: {list(self._factors.keys())}")
        else:
            target_factors = list(self._factors.values())

        signals: List[QuantSignal] = []
        for factor in target_factors:
            sig = factor.compute(bars)
            signals.append(sig)

        current_timestamp = bars[-1].timestamp

        # Compute category-weighted composite score
        # Weighted sum: sum(category_weight * direction_multiplier * strength) / sum(category_weights)
        category_scores: Dict[SignalCategory, List[float]] = {cat: [] for cat in SignalCategory}
        for s in signals:
            dir_mult = 1.0 if s.direction == SignalDirection.BULLISH else (-1.0 if s.direction == SignalDirection.BEARISH else 0.0)
            score = dir_mult * s.strength
            category_scores[s.category].append(score)

        total_weight = 0.0
        weighted_score_sum = 0.0

        for cat, scores in category_scores.items():
            if scores:
                cat_avg = sum(scores) / len(scores)
                w = self.CATEGORY_WEIGHTS.get(cat, 0.20)
                weighted_score_sum += cat_avg * w
                total_weight += w

        composite_score = (weighted_score_sum / total_weight) if total_weight > 0 else 0.0
        composite_score = max(-1.0, min(1.0, composite_score))

        # Categorize composite conviction
        if composite_score >= 0.20:
            composite_direction = SignalDirection.BULLISH
        elif composite_score <= -0.20:
            composite_direction = SignalDirection.BEARISH
        else:
            composite_direction = SignalDirection.NEUTRAL

        bull_count = sum(1 for s in signals if s.direction == SignalDirection.BULLISH)
        bear_count = sum(1 for s in signals if s.direction == SignalDirection.BEARISH)
        neutral_count = sum(1 for s in signals if s.direction == SignalDirection.NEUTRAL)

        summary = (
            f"Quant Signal Assessment for {symbol} at {current_timestamp.strftime('%Y-%m-%d %H:%M UTC')}: "
            f"{composite_direction.value} conviction (composite score: {composite_score:+.2f}). "
            f"Consensus breakdown across {len(signals)} factors: {bull_count} Bullish, {bear_count} Bearish, {neutral_count} Neutral."
        )

        return SignalBatch(
            symbol=symbol,
            timestamp=current_timestamp,
            signals=signals,
            composite_direction=composite_direction,
            composite_score=round(composite_score, 3),
            summary=summary,
        )


# Global default quant signal engine instance
quant_engine = QuantSignalEngine()
