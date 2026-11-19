from __future__ import annotations
from decimal import Decimal
from typing import List, Optional
from app.schemas.market_making import (
    BasketComponent,
    BasketArbitrageOpportunity,
    ArbitrageAction,
)


class BasketArbitrageEngine:
    """
    Replicates Jane Street's Electronic Trading Challenge ETF / Basket Arbitrage Strategy.

    Evaluates relative value between an ETF/basket asset and its underlying constituents:
    1. Synthetic NAV = sum(weight_i * price_i)
    2. Mispricing Spread (bps) = ((P_basket - NAV) / NAV) * 10,000
    3. Friction Threshold = Taker Fees + Execution Slippage Allowance
    4. Actionable Multi-Leg Execution Signal when |Mispricing| > Friction Threshold
    """

    def __init__(
        self,
        min_arbitrage_threshold_bps: float = 8.0,  # 8 bps minimal mispricing to trigger
        fee_rate_bps: float = 3.0,                 # 3 bps estimated roundtrip fee
        slippage_allowance_bps: float = 2.0,       # 2 bps estimated cross-spread slippage
    ):
        self.min_arbitrage_threshold_bps = min_arbitrage_threshold_bps
        self.fee_rate_bps = fee_rate_bps
        self.slippage_allowance_bps = slippage_allowance_bps

    def compute_synthetic_nav(self, components: List[BasketComponent]) -> Decimal:
        """
        Calculates Net Asset Value of the composite basket:
        NAV = sum(weight_i * price_i)
        """
        if not components:
            raise ValueError("Cannot calculate synthetic NAV with empty components list.")

        total_nav = Decimal("0")
        for comp in components:
            total_nav += comp.weight * comp.current_price
        return total_nav

    def evaluate_arbitrage(
        self,
        basket_symbol: str,
        basket_market_price: Decimal,
        components: List[BasketComponent],
        recommended_quantity: Decimal = Decimal("1.0"),
        custom_threshold_bps: Optional[float] = None,
    ) -> BasketArbitrageOpportunity:
        """
        Detects mispricing and evaluates net arbitrage profitability.
        """
        if basket_market_price <= Decimal("0"):
            raise ValueError(f"Basket market price must be > 0. Received: {basket_market_price}")

        synthetic_nav = self.compute_synthetic_nav(components)
        if synthetic_nav <= Decimal("0"):
            raise ValueError(f"Synthetic NAV must be > 0. Received: {synthetic_nav}")

        # Mispricing in basis points: ((Basket - NAV) / NAV) * 10000
        mispricing_fraction = (basket_market_price - synthetic_nav) / synthetic_nav
        mispricing_bps = float(mispricing_fraction * Decimal("10000"))

        threshold = custom_threshold_bps or self.min_arbitrage_threshold_bps
        total_costs_bps = (self.fee_rate_bps * 2.0) + self.slippage_allowance_bps
        abs_mispricing = abs(mispricing_bps)

        action = ArbitrageAction.NO_ARBITRAGE
        net_profit_bps = 0.0
        confidence = 0.0

        if abs_mispricing > threshold:
            net_profit_bps = abs_mispricing - total_costs_bps

            if net_profit_bps > 0:
                # Confidence scales with edge over costs
                confidence = min(0.99, round(0.5 + (net_profit_bps / (threshold * 3.0)) * 0.49, 3))

                if mispricing_bps < 0:
                    # Basket is cheaper than NAV: BUY Basket, SELL/Short components
                    action = ArbitrageAction.BUY_BASKET_SELL_COMPONENTS
                    explanation = (
                        f"Basket {basket_symbol} is trading at a {abs(mispricing_bps):.2f} bps discount "
                        f"relative to NAV ({synthetic_nav:.4f} vs market {basket_market_price:.4f}). "
                        f"Net profit after costs: {net_profit_bps:.2f} bps. "
                        f"Action: Buy basket and short underlying components."
                    )
                else:
                    # Basket is more expensive than NAV: SELL Basket, BUY components
                    action = ArbitrageAction.SELL_BASKET_BUY_COMPONENTS
                    explanation = (
                        f"Basket {basket_symbol} is trading at a {mispricing_bps:.2f} bps premium "
                        f"relative to NAV ({synthetic_nav:.4f} vs market {basket_market_price:.4f}). "
                        f"Net profit after costs: {net_profit_bps:.2f} bps. "
                        f"Action: Short basket and buy underlying components."
                    )
            else:
                explanation = (
                    f"Mispricing of {abs_mispricing:.2f} bps detected, but estimated transaction "
                    f"costs & slippage ({total_costs_bps:.2f} bps) exceed edge. No arbitrage executed."
                )
        else:
            explanation = (
                f"Basket {basket_symbol} is fairly priced relative to components "
                f"(spread {mispricing_bps:.2f} bps within +/-{threshold:.2f} bps buffer)."
            )

        return BasketArbitrageOpportunity(
            basket_symbol=basket_symbol,
            components=components,
            basket_market_price=basket_market_price,
            synthetic_nav=synthetic_nav,
            mispricing_bps=round(mispricing_bps, 2),
            net_profit_bps=round(net_profit_bps, 2),
            action=action,
            recommended_basket_quantity=recommended_quantity,
            confidence=confidence,
            explanation=explanation,
        )


basket_arbitrage_engine = BasketArbitrageEngine()
