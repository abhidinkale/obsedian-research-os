from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Tuple, Dict, Any, Set
from app.schemas.market_data import CanonicalBar, validate_utc_timestamp


def validate_ohlc_values(
    open_price: Decimal,
    high_price: Decimal,
    low_price: Decimal,
    close_price: Decimal,
    volume: Decimal,
) -> Tuple[bool, List[str]]:
    """
    Validates standard OHLC relationships and positive value rules.
    """
    errors: List[str] = []

    if open_price <= 0:
        errors.append(f"Open price must be positive, got {open_price}")
    if high_price <= 0:
        errors.append(f"High price must be positive, got {high_price}")
    if low_price <= 0:
        errors.append(f"Low price must be positive, got {low_price}")
    if close_price <= 0:
        errors.append(f"Close price must be positive, got {close_price}")
    if volume < 0:
        errors.append(f"Volume must be non-negative, got {volume}")

    if high_price < low_price:
        errors.append(f"High price ({high_price}) cannot be less than low price ({low_price})")
    if high_price < open_price:
        errors.append(f"High price ({high_price}) cannot be less than open price ({open_price})")
    if high_price < close_price:
        errors.append(f"High price ({high_price}) cannot be less than close price ({close_price})")

    if low_price > open_price:
        errors.append(f"Low price ({low_price}) cannot be greater than open price ({open_price})")
    if low_price > close_price:
        errors.append(f"Low price ({low_price}) cannot be greater than close price ({close_price})")

    return len(errors) == 0, errors


def validate_chronological_bars(bars: List[CanonicalBar]) -> Tuple[bool, List[str]]:
    """
    Verifies that bars are strictly ordered chronologically by timestamp (ascending).
    """
    errors: List[str] = []
    if len(bars) <= 1:
        return True, errors

    for i in range(1, len(bars)):
        prev_ts = bars[i - 1].timestamp
        curr_ts = bars[i].timestamp
        if curr_ts < prev_ts:
            errors.append(
                f"Bar sequence inverted at index {i}: timestamp {curr_ts} is earlier than previous {prev_ts}"
            )
        elif curr_ts == prev_ts:
            errors.append(f"Duplicate timestamp found in bar sequence at index {i}: {curr_ts}")

    return len(errors) == 0, errors


def deduplicate_bars(bars: List[CanonicalBar]) -> List[CanonicalBar]:
    """
    Deduplicates a list of bars by (symbol, timeframe, timestamp),
    keeping the latest retrieved entry if multiple exist, and returns
    them sorted strictly in ascending chronological order.
    """
    seen: Dict[Tuple[str, str, datetime], CanonicalBar] = {}
    for bar in bars:
        key = (bar.symbol, bar.timeframe.value, bar.timestamp)
        if key not in seen:
            seen[key] = bar
        else:
            # If duplicate timestamp exists, keep the one with the newest retrieval timestamp
            if bar.provenance.retrieved_at >= seen[key].provenance.retrieved_at:
                seen[key] = bar

    # Sort strictly ascending by timestamp
    deduped = sorted(seen.values(), key=lambda b: b.timestamp)
    return deduped
