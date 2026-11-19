from __future__ import annotations
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum
from datetime import datetime, timezone


class ADRArbitrageAction(str, Enum):
    BUY_ADR_SELL_LOCAL = "BUY_ADR_SELL_LOCAL"
    SELL_ADR_BUY_LOCAL = "SELL_ADR_BUY_LOCAL"
    NO_ARBITRAGE = "NO_ARBITRAGE"


class ADRArbitrageOpportunity(BaseModel):
    """
    Detected dual-listing / ADR arbitrage opportunity.
    Directly replicates Jane Street's ETC dual-listing arbitrage strategy.
    """
    model_config = ConfigDict(from_attributes=True)

    local_symbol: str
    adr_symbol: str
    local_price: Decimal = Field(..., gt=0)
    adr_price: Decimal = Field(..., gt=0)
    conversion_ratio: Decimal = Field(default=Decimal("1.0"), gt=0, description="Number of local shares per ADR")
    implied_local_price_from_adr: Decimal = Field(..., gt=0)
    mispricing_bps: float = Field(..., description="Basis difference in bps between ADR and Local asset")
    net_profit_bps: float = Field(..., description="Net profit after deducting friction, fees, and cross-spread slippage")
    action: ADRArbitrageAction
    confidence: float = Field(..., ge=0.0, le=1.0)
    explanation: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ADRArbitrageEngine:
    """
    Evaluates dual-listing mispricings between an ADR (American Depositary Receipt)
    or secondary cross-venue asset and its primary underlying asset.
    """

    def __init__(
        self,
        min_threshold_bps: float = 6.0,
        fee_rate_bps: float = 2.0,
        slippage_allowance_bps: float = 1.5,
    ):
        self.min_threshold_bps = min_threshold_bps
        self.fee_rate_bps = fee_rate_bps
        self.slippage_allowance_bps = slippage_allowance_bps

    def evaluate_arbitrage(
        self,
        local_symbol: str,
        adr_symbol: str,
        local_price: Decimal,
        adr_price: Decimal,
        conversion_ratio: Decimal = Decimal("1.0"),
        custom_threshold_bps: Optional[float] = None,
    ) -> ADRArbitrageOpportunity:
        if local_price <= Decimal("0") or adr_price <= Decimal("0") or conversion_ratio <= Decimal("0"):
            raise ValueError("Prices and conversion ratio must be strictly positive.")

        # Implied local price = ADR price / conversion ratio
        implied_local_price = adr_price / conversion_ratio

        # Basis in basis points: ((Implied Local - Local) / Local) * 10,000
        mispricing_fraction = (implied_local_price - local_price) / local_price
        mispricing_bps = float(mispricing_fraction * Decimal("10000"))

        threshold = custom_threshold_bps or self.min_threshold_bps
        total_costs_bps = (self.fee_rate_bps * 2.0) + self.slippage_allowance_bps
        abs_mispricing = abs(mispricing_bps)

        action = ADRArbitrageAction.NO_ARBITRAGE
        net_profit_bps = 0.0
        confidence = 0.0

        if abs_mispricing > threshold:
            net_profit_bps = abs_mispricing - total_costs_bps

            if net_profit_bps > 0:
                confidence = min(0.99, round(0.5 + (net_profit_bps / (threshold * 3.0)) * 0.49, 3))

                if mispricing_bps < 0:
                    # Implied local from ADR is cheaper than Local: BUY ADR, SELL Local
                    action = ADRArbitrageAction.BUY_ADR_SELL_LOCAL
                    explanation = (
                        f"ADR {adr_symbol} is trading at a {abs(mispricing_bps):.2f} bps discount "
                        f"relative to local asset {local_symbol} (Implied ${implied_local_price:.4f} vs Local ${local_price:.4f}). "
                        f"Net profit after costs: {net_profit_bps:.2f} bps. Action: Buy ADR and short local stock."
                    )
                else:
                    # Implied local from ADR is more expensive than Local: SELL ADR, BUY Local
                    action = ADRArbitrageAction.SELL_ADR_BUY_LOCAL
                    explanation = (
                        f"ADR {adr_symbol} is trading at a {mispricing_bps:.2f} bps premium "
                        f"relative to local asset {local_symbol} (Implied ${implied_local_price:.4f} vs Local ${local_price:.4f}). "
                        f"Net profit after costs: {net_profit_bps:.2f} bps. Action: Short ADR and buy local stock."
                    )
            else:
                explanation = (
                    f"ADR mispricing of {abs_mispricing:.2f} bps detected, but estimated transaction "
                    f"fees & slippage ({total_costs_bps:.2f} bps) exceed edge. No arbitrage executed."
                )
        else:
            explanation = (
                f"Dual-listed pair {adr_symbol}/{local_symbol} is fairly priced "
                f"(spread {mispricing_bps:.2f} bps within +/-{threshold:.2f} bps buffer)."
            )

        return ADRArbitrageOpportunity(
            local_symbol=local_symbol,
            adr_symbol=adr_symbol,
            local_price=local_price,
            adr_price=adr_price,
            conversion_ratio=conversion_ratio,
            implied_local_price_from_adr=implied_local_price,
            mispricing_bps=round(mispricing_bps, 2),
            net_profit_bps=round(net_profit_bps, 2),
            action=action,
            confidence=confidence,
            explanation=explanation,
        )


adr_arbitrage_engine = ADRArbitrageEngine()
