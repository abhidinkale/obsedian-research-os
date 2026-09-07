from __future__ import annotations
from enum import Enum
from datetime import datetime
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.market import MarketType
from app.schemas.market_data import Timeframe


class SignalDirection(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    NEUTRAL = "NEUTRAL"


class SignalCategory(str, Enum):
    MOMENTUM = "MOMENTUM"
    TREND = "TREND"
    VOLATILITY = "VOLATILITY"
    VOLUME = "VOLUME"
    MEAN_REVERSION = "MEAN_REVERSION"


class QuantSignal(BaseModel):
    """
    Standardized, explainable quantitative signal.
    Every signal explicitly exposes its inputs, timestamp, value, direction, strength, and rationale.
    """
    model_config = ConfigDict(from_attributes=True)

    signal_name: str = Field(..., description="Unique factor identifier (e.g. rsi_14, sma_trend)")
    category: SignalCategory = Field(..., description="Factor classification")
    symbol: str = Field(..., description="Target instrument symbol")
    timestamp: datetime = Field(..., description="Decision timestamp in UTC")
    value: float = Field(..., description="Raw computed numerical value of the factor")
    direction: SignalDirection = Field(..., description="Categorical interpretation: BULLISH, BEARISH, NEUTRAL")
    strength: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Confidence or intensity of the signal normalized to [0.0, 1.0]",
    )
    inputs: Dict[str, Any] = Field(default_factory=dict, description="Parameters and values used in computation")
    explanation: str = Field(..., description="Human-readable explanation of why this signal was generated")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional diagnostic context (e.g. bands, thresholds)")


class SignalBatch(BaseModel):
    """
    Comprehensive snapshot of all quant signals computed for an asset at a single decision point.
    """
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    timestamp: datetime
    signals: List[QuantSignal]
    composite_direction: SignalDirection
    composite_score: float = Field(
        ...,
        ge=-1.0,
        le=1.0,
        description="Weighted aggregate conviction score from -1.0 (strongly bearish) to +1.0 (strongly bullish)",
    )
    summary: str


class FactorMetadata(BaseModel):
    name: str
    category: SignalCategory
    description: str
    parameters: Dict[str, Any]


class SignalComputeRequest(BaseModel):
    symbol: str = "BTC/USDT"
    market_type: MarketType = MarketType.CRYPTO
    timeframe: Timeframe = Timeframe.D1
    limit: int = Field(default=60, ge=20, le=500, description="Number of historical bars to retrieve for factor lookback")
    factors: Optional[List[str]] = Field(None, description="Optional subset of factors to evaluate")
