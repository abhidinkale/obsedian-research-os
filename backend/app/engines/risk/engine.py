from __future__ import annotations
import uuid
from decimal import Decimal
from typing import List, Dict, Optional, Tuple, Any
from app.schemas.risk import RiskParameters, TargetAllocationItem
from app.schemas.thesis import InvestmentThesisRead, ThesisDirection


class RiskEngine:
    """
    Mathematical Risk Engine enforcing portfolio guardrails:
    - Single position concentration limits
    - Gross exposure caps
    - Minimum cash reserve floor
    - Volatility-adjusted conviction sizing
    - Trailing drawdown circuit breaker protection
    """

    def __init__(self, parameters: Optional[RiskParameters] = None):
        self.params = parameters or RiskParameters()

    def check_circuit_breaker(
        self,
        total_equity: Decimal,
        high_water_mark: Decimal,
    ) -> Tuple[bool, float, float]:
        """
        Calculates trailing drawdown against high water mark and checks circuit breaker.
        Returns: (is_breached, current_drawdown_pct, max_limit_pct)
        """
        if high_water_mark <= Decimal("0.00") or total_equity >= high_water_mark:
            return False, 0.0, self.params.max_portfolio_drawdown_pct

        drawdown = float((high_water_mark - total_equity) / high_water_mark)
        is_breached = drawdown >= self.params.max_portfolio_drawdown_pct
        return is_breached, drawdown, self.params.max_portfolio_drawdown_pct

    def compute_allocations(
        self,
        candidate_theses: List[Tuple[InvestmentThesisRead, Optional[float]]],  # (thesis, asset_volatility_annualized)
        total_equity: Decimal,
        high_water_mark: Decimal,
    ) -> Tuple[List[TargetAllocationItem], float, Decimal, Dict[str, Any]]:
        """
        Computes mathematically risk-constrained target allocations for active candidate theses.

        Returns:
            - allocations: List[TargetAllocationItem]
            - target_cash_weight: float
            - target_cash_value: Decimal
            - risk_summary: Dict[str, Any]
        """
        cb_active, current_dd, max_dd = self.check_circuit_breaker(total_equity, high_water_mark)

        if not candidate_theses or total_equity <= Decimal("0.00"):
            return [], 1.0, total_equity, {
                "circuit_breaker_active": cb_active,
                "current_drawdown_pct": current_dd,
                "gross_exposure_pct": 0.0,
                "cash_reserve_pct": 1.0,
            }

        allocations: List[TargetAllocationItem] = []
        raw_weights: List[float] = []

        # 1. Individual sizing: conviction-based with volatility scaling
        for thesis, asset_vol in candidate_theses:
            notes: List[str] = []
            conviction = float(thesis.conviction_score)

            # Directional eligibility: Only BULLISH qualifies for long position
            if thesis.direction != ThesisDirection.BULLISH:
                allocations.append(
                    TargetAllocationItem(
                        symbol=thesis.symbol,
                        market_type=thesis.market_type,
                        thesis_id=thesis.id,
                        conviction_score=conviction,
                        direction=thesis.direction.value,
                        raw_weight=0.0,
                        target_weight=0.0,
                        target_value=Decimal("0.00"),
                        risk_notes=[f"Non-bullish direction ({thesis.direction.value}): target weight set to 0.0%"],
                    )
                )
                continue

            # Base weight proportional to conviction
            base_w = self.params.max_single_position_pct * conviction
            raw_w = base_w

            # Volatility scaling
            if (
                self.params.target_volatility_annualized is not None
                and asset_vol is not None
                and asset_vol > self.params.target_volatility_annualized
                and asset_vol > 0.0
            ):
                vol_scalar = self.params.target_volatility_annualized / asset_vol
                raw_w = base_w * vol_scalar
                notes.append(
                    f"Volatility scaling applied: asset vol {asset_vol * 100:.1f}% exceeds target "
                    f"{self.params.target_volatility_annualized * 100:.1f}% (scalar: {vol_scalar:.3f})"
                )

            # Concentration cap
            if raw_w > self.params.max_single_position_pct:
                notes.append(
                    f"Single position capped at {self.params.max_single_position_pct * 100:.1f}% "
                    f"(uncapped: {raw_w * 100:.1f}%)"
                )
                raw_w = self.params.max_single_position_pct

            # Circuit breaker derisking
            if cb_active:
                raw_w *= 0.50
                notes.append(
                    f"Circuit breaker active (drawdown: {current_dd * 100:.1f}% >= limit {max_dd * 100:.1f}%): "
                    f"position halved to {raw_w * 100:.1f}%"
                )

            allocations.append(
                TargetAllocationItem(
                    symbol=thesis.symbol,
                    market_type=thesis.market_type,
                    thesis_id=thesis.id,
                    conviction_score=conviction,
                    direction=thesis.direction.value,
                    raw_weight=round(base_w, 4),
                    target_weight=round(raw_w, 4),
                    target_value=Decimal("0.00"),  # will be computed after portfolio-level scaling
                    risk_notes=notes,
                )
            )

        # 2. Portfolio-level constraints: Gross exposure & minimum cash floor
        total_long_w = sum(a.target_weight for a in allocations)
        effective_max_exposure = min(
            self.params.max_gross_exposure_pct,
            1.0 - self.params.min_cash_reserve_pct,
        )

        if total_long_w > effective_max_exposure and total_long_w > 0.0:
            scale = effective_max_exposure / total_long_w
            for a in allocations:
                if a.target_weight > 0.0:
                    a.target_weight = round(a.target_weight * scale, 4)
                    a.risk_notes.append(
                        f"Portfolio gross exposure scaled from {total_long_w * 100:.1f}% to "
                        f"{effective_max_exposure * 100:.1f}% (scale: {scale:.3f})"
                    )

        # 3. Finalize dollar values and cash buffer
        gross_exposure_w = sum(a.target_weight for a in allocations)
        target_cash_w = max(0.0, round(1.0 - gross_exposure_w, 4))

        for a in allocations:
            a.target_value = Decimal(str(round(float(total_equity) * a.target_weight, 2)))

        target_cash_val = Decimal(str(round(float(total_equity) * target_cash_w, 2)))

        risk_summary = {
            "circuit_breaker_active": cb_active,
            "current_drawdown_pct": round(current_dd, 4),
            "max_drawdown_limit_pct": self.params.max_portfolio_drawdown_pct,
            "gross_exposure_pct": round(gross_exposure_w, 4),
            "target_cash_weight": round(target_cash_w, 4),
            "min_cash_reserve_pct": self.params.min_cash_reserve_pct,
            "allocated_assets_count": len([a for a in allocations if a.target_weight > 0.0]),
        }

        return allocations, target_cash_w, target_cash_val, risk_summary
