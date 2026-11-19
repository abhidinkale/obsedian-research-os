from __future__ import annotations
from decimal import Decimal, ROUND_HALF_UP, ROUND_FLOOR, ROUND_CEILING
from typing import Optional, Tuple, Dict, Any
from app.schemas.market_making import (
    OrderBookDepth,
    MarketMakingQuote,
    QuotingStatus,
)


class FairValuePricingEngine:
    """
    Computes fair value and optimal two-sided quotes using:
    1. Order Book Micro-Price (Volume-weighted mid price)
    2. Avellaneda-Stoikov Inventory Skew Model:
       r(s, q) = s - q * gamma * (sigma ** 2)
       where:
         s = micro_price (or mid_price)
         q = normalized inventory position
         gamma = risk aversion coefficient
         sigma = volatility
    3. Tick size quantization and spread safety guardrails (preventing crossed quotes).
    """

    def __init__(
        self,
        default_spread_bps: float = 10.0,
        risk_aversion: float = 0.5,
        default_volatility: float = 0.02,
        default_order_qty: Decimal = Decimal("0.10"),
    ):
        self.default_spread_bps = default_spread_bps
        self.risk_aversion = risk_aversion
        self.default_volatility = default_volatility
        self.default_order_qty = default_order_qty

    def compute_reservation_price(
        self,
        reference_price: Decimal,
        current_inventory: Decimal,
        inventory_limit: Decimal,
        risk_aversion: Optional[float] = None,
        volatility: Optional[float] = None,
    ) -> Tuple[Decimal, Decimal]:
        """
        Calculates the Avellaneda-Stoikov reservation price:
        r = s - skew_offset
        where skew_offset = q_ratio * gamma * (sigma^2) * s

        Returns:
            (reservation_price, skew_offset)
        """
        gamma = risk_aversion if risk_aversion is not None else self.risk_aversion
        sigma = volatility if volatility is not None else self.default_volatility

        if inventory_limit <= Decimal("0"):
            inventory_limit = Decimal("1.0")

        # Inventory ratio normalized to [-1.0, 1.0] if bounded, or absolute
        inv_ratio = float(current_inventory / inventory_limit)
        inv_ratio = max(-2.0, min(2.0, inv_ratio))

        # Skew adjustment proportional to inventory, risk aversion, and variance
        variance = sigma ** 2
        skew_multiplier = inv_ratio * gamma * variance
        skew_offset = reference_price * Decimal(str(skew_multiplier))

        reservation_price = reference_price - skew_offset
        return reservation_price, skew_offset

    def generate_quote(
        self,
        book: OrderBookDepth,
        current_inventory: Decimal = Decimal("0"),
        inventory_limit: Decimal = Decimal("5.0"),
        target_spread_bps: Optional[float] = None,
        order_quantity: Optional[Decimal] = None,
        tick_size: Decimal = Decimal("0.01"),
        risk_aversion: Optional[float] = None,
        volatility: Optional[float] = None,
    ) -> MarketMakingQuote:
        """
        Generates optimal bid and ask quotes centered around reservation price.
        """
        if not book.mid_price or book.mid_price <= Decimal("0"):
            raise ValueError(f"Cannot generate quote for empty or invalid order book: {book.symbol}")

        # Step 1: Compute baseline fair price (micro-price with fallback to mid)
        fair_price = book.micro_price or book.mid_price
        mid_price = book.mid_price

        # Step 2: Apply inventory skew (Avellaneda-Stoikov)
        reservation_price, skew_offset = self.compute_reservation_price(
            reference_price=fair_price,
            current_inventory=current_inventory,
            inventory_limit=inventory_limit,
            risk_aversion=risk_aversion,
            volatility=volatility,
        )

        # Step 3: Determine half-spread
        spread_bps = target_spread_bps if target_spread_bps is not None else self.default_spread_bps
        spread_fraction = Decimal(str(spread_bps / 10000.0))
        half_spread = (reservation_price * spread_fraction) / Decimal("2")

        # Minimum half-spread must be at least 1 tick
        if half_spread < tick_size:
            half_spread = tick_size

        raw_bid = reservation_price - half_spread
        raw_ask = reservation_price + half_spread

        # Step 4: Quantize to tick size
        # Round bid down to tick, round ask up to tick to prevent narrowing below tick_size
        bid_price = (raw_bid / tick_size).quantize(Decimal("1"), rounding=ROUND_FLOOR) * tick_size
        ask_price = (raw_ask / tick_size).quantize(Decimal("1"), rounding=ROUND_CEILING) * tick_size

        # Safety check: ensure bid is strictly below ask
        if bid_price >= ask_price:
            ask_price = bid_price + tick_size

        # Step 5: Size allocation & inventory limit check
        qty = order_quantity or self.default_order_qty
        bid_qty = qty
        ask_qty = qty

        status = QuotingStatus.ACTIVE
        diagnostics: Dict[str, Any] = {
            "book_imbalance": round(book.order_book_imbalance, 4),
            "micro_price": float(fair_price),
            "reservation_price": float(reservation_price),
            "skew_offset": float(skew_offset),
            "tick_size": float(tick_size),
        }

        # Check inventory boundary conditions
        if current_inventory >= inventory_limit:
            # Long inventory limit hit: Stop buying, only quote ask to offload inventory
            status = QuotingStatus.THROTTLED
            bid_qty = Decimal("0")
            diagnostics["inventory_limit_notice"] = "Long limit reached: bid quoting suppressed"
        elif current_inventory <= -inventory_limit:
            # Short inventory limit hit: Stop selling, only quote bid to cover inventory
            status = QuotingStatus.THROTTLED
            ask_qty = Decimal("0")
            diagnostics["inventory_limit_notice"] = "Short limit reached: ask quoting suppressed"

        # Effective quoted spread in bps
        effective_spread_bps = float(((ask_price - bid_price) / reservation_price) * Decimal("10000"))

        return MarketMakingQuote(
            symbol=book.symbol,
            bid_price=bid_price,
            bid_quantity=bid_qty if bid_qty > Decimal("0") else Decimal("0.0001"),
            ask_price=ask_price,
            ask_quantity=ask_qty if ask_qty > Decimal("0") else Decimal("0.0001"),
            fair_price=reservation_price.quantize(tick_size, rounding=ROUND_HALF_UP),
            mid_price=mid_price.quantize(tick_size, rounding=ROUND_HALF_UP),
            spread_bps=effective_spread_bps,
            inventory_skew_offset=skew_offset.quantize(tick_size, rounding=ROUND_HALF_UP),
            current_inventory=current_inventory,
            inventory_limit=inventory_limit,
            status=status,
            diagnostics=diagnostics,
        )


fair_value_engine = FairValuePricingEngine()
