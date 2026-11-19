#!/usr/bin/env python3
from __future__ import annotations
"""
OBSEDIAN - Milestone 8: Jane Street High-Frequency Market Making & Basket Arbitrage Engine Demonstration

Demonstrates the 3-layer architecture inspired by Jane Street's Electronic Trading Challenge (ETC)
and autonomous multi-agent quantitative trading systems:

1. LEVEL-2 ORDER BOOK & MICRO-PRICE ESTIMATION
       ↓
2. AVELLANEDA-STOIKOV INVENTORY-SKEWED MARKET MAKING
       ↓
3. JANE STREET SYNTHETIC ETF / BASKET ARBITRAGE
       ↓
4. 24/7 AGENTIC GUARDIAN SURVEILLANCE & DYNAMIC KILL SWITCH
       ↓
5. ELECTRONIC TRADING CHALLENGE (ETC) MATCHING SIMULATION SANDBOX
"""

import os
import sys
from decimal import Decimal
from datetime import datetime, timezone

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.schemas.market import MarketType
from app.schemas.market_making import (
    OrderBookDepth,
    OrderBookLevel,
    BasketComponent,
    SimulationConfig,
)
from app.engines.market_making.fair_value import fair_value_engine
from app.engines.market_making.basket_arbitrage import basket_arbitrage_engine
from app.engines.market_making.guardian import guardian_agent
from app.engines.market_making.simulator import market_making_simulator


def print_header(title: str):
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80)


def demo_order_book_and_inventory_skew():
    print_header("PHASE 1: ORDER BOOK DEPTH & AVELLANEDA-STOIKOV INVENTORY SKEWING")

    book = OrderBookDepth(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        bids=[
            OrderBookLevel(price=Decimal("99950.00"), quantity=Decimal("4.5")),
            OrderBookLevel(price=Decimal("99900.00"), quantity=Decimal("10.0")),
        ],
        asks=[
            OrderBookLevel(price=Decimal("100050.00"), quantity=Decimal("1.5")),
            OrderBookLevel(price=Decimal("100100.00"), quantity=Decimal("8.0")),
        ],
    )

    print(f"Instrument:             {book.symbol}")
    print(f"Best Bid / Best Ask:    ${book.best_bid:,.2f} / ${book.best_ask:,.2f}")
    print(f"Order Book Mid Price:   ${book.mid_price:,.2f}")
    print(f"Weighted Micro-Price:   ${book.micro_price:,.2f} (Weighting Bid Depth 4.5 vs Ask Depth 1.5)")
    print(f"Order Book Imbalance:   {book.order_book_imbalance:+.2%} (Strong buy-side depth)")
    print(f"Market Spread:          ${book.spread:,.2f} ({book.spread_bps:.1f} bps)")

    print("\nEvaluating Quotes across Inventory Regimes (Limit = 10.0 BTC):")
    regimes = [
        ("Neutral (q = 0.0 BTC)", Decimal("0.0")),
        ("Long Heavy (q = +7.5 BTC)", Decimal("7.5")),
        ("Short Heavy (q = -7.5 BTC)", Decimal("-7.5")),
        ("Max Long Boundary (q = +10.0 BTC)", Decimal("10.0")),
    ]

    for label, inv in regimes:
        quote = fair_value_engine.generate_quote(
            book=book,
            current_inventory=inv,
            inventory_limit=Decimal("10.0"),
            target_spread_bps=10.0,
            tick_size=Decimal("0.50"),
        )
        print(f"\n  • {label}:")
        print(f"    - Quoted Bid:       ${quote.bid_price:,.2f} (Qty: {quote.bid_quantity})")
        print(f"    - Quoted Ask:       ${quote.ask_price:,.2f} (Qty: {quote.ask_quantity})")
        print(f"    - Reservation Price:${quote.fair_price:,.2f} (Skew Offset: ${quote.inventory_skew_offset:+,.2f})")
        print(f"    - Quoting Status:   {quote.status.value}")


def demo_jane_street_basket_arbitrage():
    print_header("PHASE 2: JANE STREET SYNTHETIC ETF / BASKET ARBITRAGE")

    components = [
        BasketComponent(symbol="BTC", weight=Decimal("0.60"), current_price=Decimal("100000.00")),
        BasketComponent(symbol="ETH", weight=Decimal("0.30"), current_price=Decimal("3000.00")),
        BasketComponent(symbol="SOL", weight=Decimal("0.10"), current_price=Decimal("200.00")),
    ]

    print("Target Basket: 'CRYPTO_MEGA_INDEX' consisting of:")
    for c in components:
        print(f"  • {c.symbol:4}: Weight {c.weight:.2f} @ ${c.current_price:,.2f}")

    # Case A: Market Discount Opportunity
    discount_market_price = Decimal("60800.00")
    opp_discount = basket_arbitrage_engine.evaluate_arbitrage(
        basket_symbol="CRYPTO_MEGA_INDEX",
        basket_market_price=discount_market_price,
        components=components,
    )

    print(f"\n[Scenario A: Market Discount]")
    print(f"  Synthetic NAV:        ${opp_discount.synthetic_nav:,.2f}")
    print(f"  Basket Market Price:  ${opp_discount.basket_market_price:,.2f}")
    print(f"  Mispricing Spread:    {opp_discount.mispricing_bps:+.2f} bps")
    print(f"  Net Profit After Fee: {opp_discount.net_profit_bps:+.2f} bps")
    print(f"  Arbitrage Action:     {opp_discount.action.value}")
    print(f"  Confidence Score:     {opp_discount.confidence:.1%}")
    print(f"  Explanation:          {opp_discount.explanation}")

    # Case B: Market Premium Opportunity
    premium_market_price = Decimal("61200.00")
    opp_premium = basket_arbitrage_engine.evaluate_arbitrage(
        basket_symbol="CRYPTO_MEGA_INDEX",
        basket_market_price=premium_market_price,
        components=components,
    )

    print(f"\n[Scenario B: Market Premium]")
    print(f"  Basket Market Price:  ${opp_premium.basket_market_price:,.2f}")
    print(f"  Mispricing Spread:    {opp_premium.mispricing_bps:+.2f} bps")
    print(f"  Net Profit After Fee: {opp_premium.net_profit_bps:+.2f} bps")
    print(f"  Arbitrage Action:     {opp_premium.action.value}")
    print(f"  Confidence Score:     {opp_premium.confidence:.1%}")


def demo_guardian_agent():
    print_header("PHASE 3: 24/7 AGENTIC GUARDIAN SURVEILLANCE & CIRCUIT BREAKER")

    print("[Audit 1: Healthy Microstructure]")
    normal = guardian_agent.assess_risk(
        symbol="BTC/USDT",
        current_inventory=Decimal("2.0"),
        inventory_limit=Decimal("10.0"),
        recent_adverse_selection_bps=2.5,
        current_volatility_pct=1.2,
    )
    print(f"  Status: {normal.status.value} | Action: {normal.action}")
    print(f"  Reasons: {normal.reasons}")

    print("\n[Audit 2: Toxic Flow Spike (Adverse Selection = 18.0 bps)]")
    toxic = guardian_agent.assess_risk(
        symbol="BTC/USDT",
        current_inventory=Decimal("4.0"),
        inventory_limit=Decimal("10.0"),
        recent_adverse_selection_bps=18.0,
    )
    print(f"  Status: {toxic.status.value} | Action: {toxic.action}")
    print(f"  Kill Switch Triggered: {toxic.kill_switch_triggered}")
    print(f"  Reasons: {toxic.reasons}")


def demo_simulation():
    print_header("PHASE 4: ELECTRONIC TRADING CHALLENGE (ETC) MATCHING SIMULATION")

    config = SimulationConfig(
        symbol="BTC/USDT",
        initial_cash=Decimal("100000.00"),
        num_ticks=100,
        base_spread_bps=12.0,
        inventory_limit=Decimal("5.0"),
        risk_aversion=0.6,
        volatility=0.03,
    )

    print(f"Running 100-Tick HFT Simulation for {config.symbol}...")
    summary = market_making_simulator.run_simulation(config=config, random_seed=42)

    print(f"\nSimulation Results:")
    print(f"  Total Ticks Processed:     {summary.total_ticks}")
    print(f"  Total Trades Executed:     {summary.total_trades} (Buys: {summary.buy_fills}, Sells: {summary.sell_fills})")
    print(f"  Initial Capital:           ${summary.initial_capital:,.2f}")
    print(f"  Final Portfolio Value:     ${summary.final_portfolio_value:,.2f}")
    print(f"  Net PnL:                   ${summary.net_pnl:+,.2f} ({summary.return_pct:+.2f}%)")
    print(f"  Annualized Sharpe Ratio:   {summary.sharpe_ratio:.2f}")
    print(f"  Max Drawdown:              {summary.max_drawdown_pct:.2f}%")
    print(f"  Final Position Inventory:  {summary.final_inventory} BTC")
    print(f"  Max Inventory Reached:     {summary.max_inventory_reached} BTC (Limit: {config.inventory_limit} BTC)")
    print(f"  Kill Switch Activations:   {summary.kill_switch_triggers}")

    print("\nSample Execution Ticks (First 5):")
    for t in summary.ticks[:5]:
        print(f"  Tick {t.tick:02d} | Mid: ${t.mid_price:,.2f} | Quoted: [${t.quoted_bid:,.2f} - ${t.quoted_ask:,.2f}] | Inv: {t.inventory} | Portfolio: ${t.portfolio_value:,.2f} | Fills: {t.trades_executed}")


if __name__ == "__main__":
    print_header("OBSEDIAN - MILESTONE 8: JANE STREET HFT & BASKET ARBITRAGE SUITE")
    demo_order_book_and_inventory_skew()
    demo_jane_street_basket_arbitrage()
    demo_guardian_agent()
    demo_simulation()
    print_header("DEMONSTRATION COMPLETED SUCCESSFULLY")
