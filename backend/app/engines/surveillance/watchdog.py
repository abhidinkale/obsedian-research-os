from __future__ import annotations
import re
import uuid
from decimal import Decimal
from datetime import datetime, timezone
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.thesis import InvestmentThesis
from app.models.ledger import DecisionLedgerEntry
from app.schemas.thesis import ThesisStatus, ThesisDirection
from app.schemas.market import MarketType
from app.schemas.surveillance import SurveillanceAlert, AlertSeverity, AlertCategory
from app.engines.thesis.service import thesis_service
from app.engines.market_data.engine import MarketDataEngine


class FalsificationWatchdog:
    """
    Surveillance watchdog evaluating active investment theses against live market data.
    Automatically detects criteria breaches and triggers atomic invalidations with audit logs.
    """

    def __init__(self, market_data_engine: Optional[MarketDataEngine] = None):
        self.market_data_engine = market_data_engine or MarketDataEngine()

    async def evaluate_active_theses(
        self,
        db: AsyncSession,
        current_prices: Optional[Dict[str, Decimal]] = None,
    ) -> Tuple[List[InvestmentThesis], List[SurveillanceAlert]]:
        """
        Scans all ACTIVE investment theses and evaluates falsification conditions.
        Returns: (invalidated_theses, emitted_alerts)
        """
        stmt = (
            select(InvestmentThesis)
            .where(InvestmentThesis.status == ThesisStatus.ACTIVE.value)
        )
        active_theses = list((await db.execute(stmt)).scalars().all())

        invalidated: List[InvestmentThesis] = []
        alerts: List[SurveillanceAlert] = []
        prices = current_prices or {}

        for thesis in active_theses:
            # 1. Resolve current market price
            price = prices.get(thesis.symbol)
            if price is None:
                try:
                    quote = await self.market_data_engine.get_latest_quote(
                        symbol=thesis.symbol,
                        market_type=MarketType(thesis.market_type),
                    )
                    price = quote.last_price
                    prices[thesis.symbol] = price
                except Exception:
                    price = None

            breached, breach_reason = self._check_falsification_breach(thesis, price)

            if breached and breach_reason:
                # 2. Execute atomic invalidation transition
                updated_thesis = await thesis_service.update_thesis_status(
                    db=db,
                    thesis_id=thesis.id,
                    new_status=ThesisStatus.INVALIDATED,
                    reason=breach_reason,
                )
                invalidated.append(updated_thesis)

                now_utc = datetime.now(timezone.utc)

                # 3. Record in Decision Ledger
                ledger_entry = DecisionLedgerEntry(
                    id=uuid.uuid4(),
                    action="THESIS_INVALIDATED",
                    actor="FALSIFICATION_WATCHDOG",
                    market_type=thesis.market_type,
                    symbol=thesis.symbol,
                    status="EXECUTED",
                    reasoning=breach_reason,
                    metadata_payload={
                        "thesis_id": str(thesis.id),
                        "thesis_title": thesis.title,
                        "market_price": float(price) if price else None,
                        "falsification_criteria": thesis.falsification_criteria,
                    },
                )
                db.add(ledger_entry)

                # 4. Emit alert
                alerts.append(
                    SurveillanceAlert(
                        severity=AlertSeverity.WARNING,
                        category=AlertCategory.FALSIFICATION,
                        symbol=thesis.symbol,
                        message=f"Thesis '{thesis.title}' INVALIDATED: {breach_reason}",
                        timestamp=now_utc,
                        details={
                            "thesis_id": str(thesis.id),
                            "breach_reason": breach_reason,
                            "price": float(price) if price else None,
                        },
                    )
                )

        if invalidated:
            await db.commit()

        return invalidated, alerts

    def _check_falsification_breach(
        self,
        thesis: InvestmentThesis,
        current_price: Optional[Decimal],
    ) -> Tuple[bool, Optional[str]]:
        """
        Evaluates heuristic and pattern-based falsification rules against market state.
        """
        criteria = (thesis.falsification_criteria or "").strip()

        # Rule 1: Conviction Deterioration Floor (Score < 0.35 on a Bullish thesis)
        if thesis.direction == ThesisDirection.BULLISH.value and thesis.conviction_score < 0.35:
            return True, f"Net conviction score deteriorated to {thesis.conviction_score * 100:.1f}% (< 35.0% floor)."

        # Rule 2: Counter-Evidence Overwhelming Supporting Evidence
        supp_count = getattr(thesis, "supporting_count", 0)
        contra_count = getattr(thesis, "contradicting_count", 0)
        if contra_count >= 5 and contra_count > (supp_count * 2):
            return True, f"Contradicting counter-evidence ({contra_count}) overwhelmingly exceeds supporting evidence ({supp_count})."

        # Rule 3: Explicit Numerical Price Floor in Falsification Criteria
        # e.g., "below $76,000", "below 75000", "Loss of 50-day moving average support ($76,028)"
        if current_price is not None and criteria:
            # Match patterns like: ($76,028) or $5,000 or $76000 or 76000.00
            price_matches = re.findall(r"\$?\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]+)?)", criteria)
            for m in price_matches:
                try:
                    clean_val = Decimal(m.replace(",", ""))
                    # If this price looks like a price level (> 100) and criteria mentions below/loss/drop
                    if clean_val > Decimal("100.0"):
                        crit_lower = criteria.lower()
                        if any(kw in crit_lower for kw in ["below", "loss", "breakdown", "drop", "<"]):
                            if thesis.direction == ThesisDirection.BULLISH.value and current_price < clean_val:
                                return True, f"Market price (${current_price:,.2f}) dropped below critical falsification threshold (${clean_val:,.2f})."
                            elif thesis.direction == ThesisDirection.BEARISH.value and current_price > clean_val:
                                return True, f"Market price (${current_price:,.2f}) broke above critical resistance threshold (${clean_val:,.2f})."
                except Exception:
                    continue

        return False, None


falsification_watchdog = FalsificationWatchdog()
