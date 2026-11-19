from __future__ import annotations
from decimal import Decimal
from typing import List, Optional, Tuple
from app.schemas.market_making import (
    QuotingStatus,
    GuardianRiskAssessment,
)


class GuardianAgent:
    """
    24/7 Autonomous Risk Guardian Agent ('Find, Test, and Kill Trades').

    Monitors market micro-structure signals to protect the market maker from toxic flow:
    1. Adverse Selection: Detects if our fills are systematically on the losing side of toxic order flow.
    2. Inventory Saturation: Flags when positions near or breach allowable hard limits.
    3. Toxicity Cascades: Intercepts streaks of one-directional fills (e.g. sharp directional sell-offs).
    4. Volatility Regimes: Evaluates realized volatility vs historical thresholds.
    5. Dynamic Circuit Breakers: Signals 'PROCEED', 'WIDEN_SPREADS', or 'CANCEL_ALL_QUOTES'.
    """

    def __init__(
        self,
        max_adverse_selection_bps: float = 12.0,  # Max allowable adverse slippage before kill switch
        max_inventory_utilization_pct: float = 90.0,
        max_consecutive_one_sided_fills: int = 4,
        volatility_warning_threshold_pct: float = 3.5,
    ):
        self.max_adverse_selection_bps = max_adverse_selection_bps
        self.max_inventory_utilization_pct = max_inventory_utilization_pct
        self.max_consecutive_one_sided_fills = max_consecutive_one_sided_fills
        self.volatility_warning_threshold_pct = volatility_warning_threshold_pct

    def assess_risk(
        self,
        symbol: str,
        current_inventory: Decimal,
        inventory_limit: Decimal,
        recent_adverse_selection_bps: float = 0.0,
        current_volatility_pct: float = 1.0,
        consecutive_one_sided_fills: int = 0,
    ) -> GuardianRiskAssessment:
        """
        Performs real-time risk assessment and determines circuit-breaker status.
        """
        reasons: List[str] = []
        action = "PROCEED"
        status = QuotingStatus.ACTIVE
        kill_switch = False

        # 1. Inventory Utilization Check
        if inventory_limit > Decimal("0"):
            utilization_pct = float(abs(current_inventory) / inventory_limit) * 100.0
        else:
            utilization_pct = 100.0

        if utilization_pct >= 100.0:
            kill_switch = True
            action = "CANCEL_ALL_QUOTES"
            status = QuotingStatus.KILL_SWITCH_ACTIVE
            reasons.append(
                f"Hard inventory limit breached: {abs(current_inventory):.2f}/{inventory_limit:.2f} "
                f"({utilization_pct:.1f}% utilization). Ceasing all market making."
            )
        elif utilization_pct >= self.max_inventory_utilization_pct:
            action = "WIDEN_SPREADS"
            status = QuotingStatus.THROTTLED
            reasons.append(
                f"Inventory warning: {utilization_pct:.1f}% of limit used. "
                f"Throttling quotes to incentivize inventory rebalancing."
            )

        # 2. Adverse Selection / Toxic Flow Check
        if recent_adverse_selection_bps >= self.max_adverse_selection_bps:
            kill_switch = True
            action = "CANCEL_ALL_QUOTES"
            status = QuotingStatus.KILL_SWITCH_ACTIVE
            reasons.append(
                f"Toxic flow detected: adverse selection ({recent_adverse_selection_bps:.2f} bps) "
                f"exceeds tolerance ({self.max_adverse_selection_bps:.2f} bps). Killing quotes."
            )

        # 3. Consecutive One-Sided Fills (Directional Avalanche)
        if consecutive_one_sided_fills >= self.max_consecutive_one_sided_fills:
            if not kill_switch:
                action = "WIDEN_SPREADS"
                status = QuotingStatus.THROTTLED
            reasons.append(
                f"Directional pressure detected: {consecutive_one_sided_fills} consecutive fills on one side. "
                f"Widening quoted spread to prevent inventory accumulation."
            )

        # 4. Volatility Regime Check
        if current_volatility_pct >= self.volatility_warning_threshold_pct:
            if not kill_switch:
                action = "WIDEN_SPREADS"
                status = QuotingStatus.THROTTLED
            reasons.append(
                f"Elevated market volatility ({current_volatility_pct:.2f}% >= "
                f"{self.volatility_warning_threshold_pct:.2f}%). Defensively expanding spread."
            )

        if not reasons:
            reasons.append("Microstructure parameters healthy. All risk checks passed.")

        return GuardianRiskAssessment(
            symbol=symbol,
            status=status,
            action=action,
            adverse_selection_bps=round(recent_adverse_selection_bps, 2),
            market_volatility_pct=round(current_volatility_pct, 2),
            inventory_utilization_pct=round(utilization_pct, 2),
            consecutive_one_sided_fills=consecutive_one_sided_fills,
            kill_switch_triggered=kill_switch,
            reasons=reasons,
        )


guardian_agent = GuardianAgent()
