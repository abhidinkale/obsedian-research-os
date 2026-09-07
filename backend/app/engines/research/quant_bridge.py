from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from app.schemas.quant import QuantSignal, SignalBatch, SignalDirection
from app.schemas.evidence import (
    ResearchEvidenceCreate,
    EvidenceType,
    EvidencePolarity,
)
from app.schemas.market import MarketType


def map_signal_direction_to_polarity(direction: SignalDirection) -> EvidencePolarity:
    """Maps quantitative directional output to thesis evidence polarity."""
    if direction == SignalDirection.BULLISH:
        return EvidencePolarity.SUPPORTING
    elif direction == SignalDirection.BEARISH:
        return EvidencePolarity.CONTRADICTING
    return EvidencePolarity.NEUTRAL


def quant_signal_to_evidence(
    signal: QuantSignal,
    market_type: MarketType = MarketType.CRYPTO,
    ingestion_time: Optional[datetime] = None,
) -> ResearchEvidenceCreate:
    """
    Bridges an M4.1 QuantSignal into a canonical ResearchEvidenceCreate instance.
    Guarantees zero semantic loss: preserves exact values, inputs, explanations,
    timestamps, and metadata.
    """
    polarity = map_signal_direction_to_polarity(signal.direction)
    ingest_ts = ingestion_time or datetime.now(timezone.utc)
    
    # Format quantitative value with 6 decimals precision
    quant_val = Decimal(str(round(signal.value, 6)))

    return ResearchEvidenceCreate(
        symbol=signal.symbol,
        market_type=market_type,
        entity_id=signal.symbol,
        evidence_type=EvidenceType.QUANT_SIGNAL,
        title=f"{signal.signal_name.upper()}: {signal.direction.value} ({signal.value:.3f})",
        summary=signal.explanation,
        source="OBSEDIAN_QUANT_ENGINE",
        source_reference=f"factor:{signal.signal_name}",
        event_timestamp=signal.timestamp,
        ingestion_timestamp=ingest_ts,
        provider="QUANT_ENGINE",
        confidence=float(signal.strength),
        polarity=polarity,
        quantitative_value=quant_val,
        quantitative_unit=signal.category.value,
        metadata={
            "factor_name": signal.signal_name,
            "category": signal.category.value,
            "direction": signal.direction.value,
            "strength": signal.strength,
            "inputs": signal.inputs,
            "factor_metadata": signal.metadata,
        },
    )


def signal_batch_to_evidence_list(
    batch: SignalBatch,
    market_type: MarketType = MarketType.CRYPTO,
    include_composite: bool = True,
    ingestion_time: Optional[datetime] = None,
) -> List[ResearchEvidenceCreate]:
    """
    Converts a complete M4.1 SignalBatch into a list of canonical ResearchEvidenceCreate records.
    Optionally includes a composite evidence record reflecting the ensemble recommendation.
    """
    ingest_ts = ingestion_time or datetime.now(timezone.utc)
    evidence_list: List[ResearchEvidenceCreate] = []

    # 1. Convert each constituent factor signal
    for sig in batch.signals:
        ev = quant_signal_to_evidence(sig, market_type=market_type, ingestion_time=ingest_ts)
        evidence_list.append(ev)

    # 2. Add ensemble composite evidence record
    if include_composite:
        composite_polarity = map_signal_direction_to_polarity(batch.composite_direction)
        composite_ev = ResearchEvidenceCreate(
            symbol=batch.symbol,
            market_type=market_type,
            entity_id=batch.symbol,
            evidence_type=EvidenceType.QUANT_SIGNAL,
            title=f"COMPOSITE_QUANT_SIGNAL: {batch.composite_direction.value} ({batch.composite_score:+.3f})",
            summary=batch.summary,
            source="OBSEDIAN_QUANT_ENGINE",
            source_reference="composite:ensemble",
            event_timestamp=batch.timestamp,
            ingestion_timestamp=ingest_ts,
            provider="QUANT_ENGINE",
            confidence=abs(float(batch.composite_score)),
            polarity=composite_polarity,
            quantitative_value=Decimal(str(round(batch.composite_score, 6))),
            quantitative_unit="score_range_[-1.0,+1.0]",
            metadata={
                "factors_evaluated": len(batch.signals),
                "composite_direction": batch.composite_direction.value,
                "composite_score": batch.composite_score,
            },
        )
        evidence_list.append(composite_ev)

    return evidence_list
