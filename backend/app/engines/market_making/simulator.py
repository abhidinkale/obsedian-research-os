from __future__ import annotations
import math
import random
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional
from datetime import datetime, timezone, timedelta
from app.schemas.market_making import (
    OrderBookDepth,
    OrderBookLevel,
    MarketMakingQuote,
    QuotingStatus,
    SimulationConfig,
    SimulationTickResult,
    SimulationSummary,
)
from app.engines.market_making.fair_value import FairValuePricingEngine
from app.engines.market_making.guardian import GuardianAgent


class MarketMakingSimulator:
    """
    Electronic Trading Challenge (ETC) Simulation Sandbox.
    Simulates high-frequency order book mechanics, incoming order flow,
    two-sided market making execution, inventory skewing, and guardian risk controls.
    """

    def __init__(
        self,
        pricing_engine: Optional[FairValuePricingEngine] = None,
        guardian: Optional[GuardianAgent] = None,
    ):
        self.pricing_engine = pricing_engine or FairValuePricingEngine()
        self.guardian = guardian or GuardianAgent()

    def run_simulation(
        self,
        config: Optional[SimulationConfig] = None,
        random_seed: int = 42,
    ) -> SimulationSummary:
        cfg = config or SimulationConfig()
        random.seed(random_seed)

        # State initialization
        mid_price = Decimal("100.00")
        cash = cfg.initial_cash
        inventory = cfg.initial_inventory
        total_trades = 0
        buy_fills = 0
        sell_fills = 0
        consecutive_one_sided = 0
        last_fill_side: Optional[str] = None
        kill_switch_triggers = 0
        max_inv_reached = Decimal("0")

        tick_results: List[SimulationTickResult] = []
        portfolio_values: List[Decimal] = []

        initial_portfolio_value = cash + (inventory * mid_price)
        portfolio_values.append(initial_portfolio_value)

        tick_time = datetime.now(timezone.utc)

        for tick in range(1, cfg.num_ticks + 1):
            tick_time += timedelta(milliseconds=100)

            # 1. Update underlying mid-price via geometric brownian step
            drift = 0.00001
            shock = random.gauss(0, cfg.volatility / math.sqrt(252 * 6.5 * 3600))
            price_multiplier = Decimal(str(1.0 + drift + shock))
            mid_price = (mid_price * price_multiplier).quantize(cfg.tick_size, rounding=ROUND_HALF_UP)
            if mid_price <= cfg.tick_size:
                mid_price = cfg.tick_size * Decimal("10")

            # 2. Build synthetic order book around mid-price
            half_spread_amt = (mid_price * Decimal(str(cfg.base_spread_bps / 20000.0))).quantize(
                cfg.tick_size, rounding=ROUND_HALF_UP
            )
            if half_spread_amt < cfg.tick_size:
                half_spread_amt = cfg.tick_size

            book = OrderBookDepth(
                symbol=cfg.symbol,
                market_type=cfg.market_type,
                bids=[
                    OrderBookLevel(price=mid_price - half_spread_amt, quantity=Decimal("1.5")),
                    OrderBookLevel(price=mid_price - (half_spread_amt * Decimal("2")), quantity=Decimal("3.0")),
                ],
                asks=[
                    OrderBookLevel(price=mid_price + half_spread_amt, quantity=Decimal("1.5")),
                    OrderBookLevel(price=mid_price + (half_spread_amt * Decimal("2")), quantity=Decimal("3.0")),
                ],
                timestamp=tick_time,
            )

            # 3. Guardian Agent risk assessment
            adverse_bps = cfg.base_spread_bps * 1.5 if (random.random() < cfg.adverse_flow_probability) else 2.0
            guardian_report = self.guardian.assess_risk(
                symbol=cfg.symbol,
                current_inventory=inventory,
                inventory_limit=cfg.inventory_limit,
                recent_adverse_selection_bps=adverse_bps,
                current_volatility_pct=cfg.volatility * 100.0,
                consecutive_one_sided_fills=consecutive_one_sided,
            )

            quoting_status = guardian_report.status
            if guardian_report.kill_switch_triggered:
                kill_switch_triggers += 1

            # Determine quoted spread based on guardian action
            effective_spread_bps = cfg.base_spread_bps
            if guardian_report.action == "WIDEN_SPREADS":
                effective_spread_bps = cfg.base_spread_bps * 2.5

            # 4. Generate two-sided market making quote
            quote = self.pricing_engine.generate_quote(
                book=book,
                current_inventory=inventory,
                inventory_limit=cfg.inventory_limit,
                target_spread_bps=effective_spread_bps,
                order_quantity=cfg.lot_size,
                tick_size=cfg.tick_size,
                risk_aversion=cfg.risk_aversion,
                volatility=cfg.volatility,
            )

            # Override status if guardian kill switch triggered
            if guardian_report.kill_switch_triggered:
                quote.status = QuotingStatus.KILL_SWITCH_ACTIVE

            # 5. Simulate incoming external orders against our quote
            trades_in_tick = 0
            if quote.status in (QuotingStatus.ACTIVE, QuotingStatus.THROTTLED):
                # 40% probability an external trade arrives in this 100ms tick
                if random.random() < 0.40:
                    trade_side = "BUY" if random.random() < 0.50 else "SELL"

                    if trade_side == "BUY" and quote.ask_quantity > Decimal("0"):
                        # External buyer lifts our quoted ask
                        fill_qty = min(quote.ask_quantity, cfg.lot_size)
                        inventory -= fill_qty
                        cash += fill_qty * quote.ask_price
                        total_trades += 1
                        sell_fills += 1
                        trades_in_tick += 1

                        if last_fill_side == "SELL":
                            consecutive_one_sided += 1
                        else:
                            consecutive_one_sided = 1
                            last_fill_side = "SELL"

                    elif trade_side == "SELL" and quote.bid_quantity > Decimal("0"):
                        # External seller hits our quoted bid
                        fill_qty = min(quote.bid_quantity, cfg.lot_size)
                        inventory += fill_qty
                        cash -= fill_qty * quote.bid_price
                        total_trades += 1
                        buy_fills += 1
                        trades_in_tick += 1

                        if last_fill_side == "BUY":
                            consecutive_one_sided += 1
                        else:
                            consecutive_one_sided = 1
                            last_fill_side = "BUY"

            # Track inventory peak
            if abs(inventory) > max_inv_reached:
                max_inv_reached = abs(inventory)

            # Mark to market portfolio valuation
            current_portfolio_value = cash + (inventory * mid_price)
            portfolio_values.append(current_portfolio_value)

            tick_results.append(
                SimulationTickResult(
                    tick=tick,
                    mid_price=mid_price,
                    fair_price=quote.fair_price,
                    quoted_bid=quote.bid_price,
                    quoted_ask=quote.ask_price,
                    inventory=inventory,
                    cash=cash.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                    portfolio_value=current_portfolio_value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                    trades_executed=trades_in_tick,
                    quoting_status=quote.status,
                )
            )

        # 6. Aggregate performance metrics
        final_portfolio_value = portfolio_values[-1]
        net_pnl = final_portfolio_value - initial_portfolio_value
        return_pct = float((net_pnl / initial_portfolio_value) * Decimal("100"))

        # Compute max drawdown
        peak = portfolio_values[0]
        max_dd = Decimal("0")
        for val in portfolio_values:
            if val > peak:
                peak = val
            dd = (peak - val) / peak if peak > Decimal("0") else Decimal("0")
            if dd > max_dd:
                max_dd = dd
        max_drawdown_pct = float(max_dd * Decimal("100"))

        # Calculate annualized Sharpe ratio of tick returns
        returns: List[float] = []
        for i in range(1, len(portfolio_values)):
            prev = float(portfolio_values[i - 1])
            curr = float(portfolio_values[i])
            if prev > 0:
                returns.append((curr - prev) / prev)

        if returns and len(returns) > 1:
            mean_ret = sum(returns) / len(returns)
            variance = sum((r - mean_ret) ** 2 for r in returns) / (len(returns) - 1)
            std_dev = math.sqrt(variance) if variance > 0 else 0.0
            # Annualization factor for ~100ms ticks in trading year
            annualized_factor = math.sqrt(252 * 6.5 * 3600 * 10)
            sharpe_ratio = round((mean_ret / std_dev) * annualized_factor, 2) if std_dev > 0 else 0.0
        else:
            sharpe_ratio = 0.0

        return SimulationSummary(
            symbol=cfg.symbol,
            total_ticks=cfg.num_ticks,
            total_trades=total_trades,
            buy_fills=buy_fills,
            sell_fills=sell_fills,
            initial_capital=cfg.initial_cash,
            final_portfolio_value=final_portfolio_value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            net_pnl=net_pnl.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            return_pct=round(return_pct, 4),
            sharpe_ratio=sharpe_ratio,
            max_drawdown_pct=round(max_drawdown_pct, 4),
            final_inventory=inventory,
            max_inventory_reached=max_inv_reached,
            kill_switch_triggers=kill_switch_triggers,
            ticks=tick_results,
        )


market_making_simulator = MarketMakingSimulator()
