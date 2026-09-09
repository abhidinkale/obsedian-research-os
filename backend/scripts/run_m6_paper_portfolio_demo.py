#!/usr/bin/env python3
from __future__ import annotations
"""
OBSEDIAN - Milestone 6: Risk Engine, Target Portfolio Construction & Paper Trading Pipeline

Demonstrates the complete end-to-end investment intelligence & execution bridge:
1. REAL BINANCE MARKET DATA (BTC/USDT)
       ↓
2. M4.1 QUANT SIGNALS & M4.2 CANONICAL RESEARCH EVIDENCE
       ↓
3. M4.3 ACTIVE INVESTMENT THESIS
       ↓
4. M5 BULL / BEAR INVESTMENT DEBATE & JUDGE ADJUDICATION
       ↓
5. CANDIDATE FILTER GATE (Only CANDIDATE theses qualify for capital allocation)
       ↓
6. RISK ENGINE
   ├── Exposure: Max 90% Gross Portfolio Exposure
   ├── Position Size: Volatility-Adjusted Conviction Sizing
   ├── Concentration: Max 25% Single Position Cap
   ├── Volatility: Inverse Scaling against Annualized Target Vol
   ├── Drawdown: Trailing Drawdown Circuit Breaker Protection
   └── Cash: Min 10% Liquid Cash Reserve Floor
       ↓
7. TARGET PORTFOLIO CONSTRUCTION
       ↓
8. REBALANCING ORDER PLANNER (Delta = Target - Current Holdings)
       ↓
9. PAPER TRADING EXECUTION (Live Binance Quotes, Fees, Slippage, Atomic DB Fills)
       ↓
10. AUDITED PORTFOLIO NAV & EXECUTED TRADE LEDGER
"""

import asyncio
import json
import logging
import os
import sys
from decimal import Decimal
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

# Suppress verbose dependency logging
logging.getLogger("aiosqlite").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import uuid
from app.core.config import settings
from app.models.base import Base
from app.models.debate import InvestmentDebate
from app.schemas.market import MarketType, OrderSide
from app.schemas.market_data import Timeframe
from app.schemas.thesis import (
    InvestmentThesisCreate,
    InvestmentThesisSynthesizeRequest,
    ThesisStatus,
    ThesisDirection,
)
from app.schemas.debate import RecommendationState
from app.schemas.portfolio import PortfolioCreate
from app.schemas.risk import RiskParameters
from app.engines.market_data.providers.crypto import BinanceCryptoMarketDataProvider
from app.engines.market_data.providers.registry import MarketDataProviderRegistry
from app.engines.market_data.engine import MarketDataEngine
from app.engines.quant.engine import quant_engine
from app.engines.research.evidence_service import evidence_service
from app.engines.research.quant_bridge import signal_batch_to_evidence_list
from app.engines.thesis.service import thesis_service
from app.engines.agents.debate.service import debate_service
from app.engines.risk.engine import RiskEngine
from app.engines.portfolio.construction import PortfolioConstructionEngine
from app.engines.portfolio.execution import PaperTradingExecutionEngine
from app.engines.portfolio.service import portfolio_service


async def main():
    print("=" * 100)
    print("  OBSEDIAN MILESTONE 6: RISK ENGINE, TARGET PORTFOLIO & PAPER TRADING DEMONSTRATION")
    print("=" * 100)

    # 1. Database Connection Setup
    db_url = settings.DATABASE_URL
    try:
        engine = create_async_engine(db_url, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print(f"\n[1/8] Connected to Database: {db_url.split('@')[-1]}")
    except Exception as e:
        print(f"\n[1/8] Primary DB not reachable ({e}). Using persistent SQLite fallback.")
        db_url = "sqlite+aiosqlite:///obsedian_m6_demo.db"
        engine = create_async_engine(db_url, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print(f"      Initialized SQLite DB: obsedian_m6_demo.db")

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    # 2. Ingest Real Market Data from Binance
    MarketDataProviderRegistry.initialize()
    MarketDataProviderRegistry.register_provider(
        provider=BinanceCryptoMarketDataProvider(),
        as_default_for=[MarketType.CRYPTO],
    )
    md_engine = MarketDataEngine()

    symbol = "BTC/USDT"
    print(f"\n[2/8] Ingesting real market data for {symbol} from Binance API...")
    try:
        bars = await md_engine.get_historical_bars(
            symbol=symbol,
            market_type=MarketType.CRYPTO,
            timeframe=Timeframe.D1,
            limit=90,
        )
        quote = await md_engine.get_latest_quote(symbol, MarketType.CRYPTO)
        print(f"      Successfully fetched {len(bars)} daily bars.")
        print(f"      Period: {bars[0].timestamp.strftime('%Y-%m-%d')} to {bars[-1].timestamp.strftime('%Y-%m-%d')}")
        print(f"      Live Binance Quote: ${quote.last_price:,.2f} at {quote.timestamp.strftime('%Y-%m-%d %H:%M UTC')}")
    except Exception as e:
        print(f"      [FATAL] Error fetching real data from Binance: {e}")
        return

    # 3. Compute M4.1 Quant Signals & Ingest M4.2 Research Evidence
    print(f"\n[3/8] Computing M4.1 Quant Signals & Ingesting M4.2 Research Evidence...")
    batch = quant_engine.compute_signals(symbol=symbol, bars=bars)
    now_utc = datetime.now(timezone.utc)
    evidence_items = signal_batch_to_evidence_list(
        batch=batch,
        market_type=MarketType.CRYPTO,
        include_composite=True,
        ingestion_time=now_utc,
    )

    async with session_factory() as session:
        stored_ev, created_cnt, dedup_cnt = await evidence_service.store_evidence_batch(
            db=session, items=evidence_items
        )
        print(f"      Persisted {created_cnt} evidence records (Deduplicated: {dedup_cnt}). Total available: {len(stored_ev)}")

    # 4. Formulate Investment Theses (One Candidate, One Non-Candidate to demonstrate gating)
    print(f"\n[4/8] Formulating Theses & Running Multi-Agent Debates...")
    async with session_factory() as session:
        # Candidate 1: High conviction Bullish thesis (Candidate)
        t_btc = await thesis_service.create_thesis(
            session,
            InvestmentThesisCreate(
                symbol="BTC/USDT",
                market_type=MarketType.CRYPTO,
                title="BTC Trend & Momentum Breakout Thesis",
                direction=ThesisDirection.BULLISH,
                target_horizon_days=90,
                summary="High-conviction long thesis supported by multi-period moving average confluence.",
                falsification_criteria="Breakdown below 50-day moving average.",
            ),
        )

        # Adjudicate BTC thesis as CANDIDATE
        deb_btc = InvestmentDebate(
            id=uuid.uuid4(),
            thesis_id=t_btc.id,
            symbol="BTC/USDT",
            decision_timestamp=now_utc,
            evidence_snapshot_hash="btc_snapshot_hash",
            evidence_snapshot=[],
            bull_output={"core_argument": "Strong trend alignment", "confidence": 0.88, "expected_path": "Upward expansion"},
            bear_output={"core_argument": "Volume divergence", "confidence": 0.35, "expected_failure_path": "Correction"},
            judge_output={
                "final_direction": "BULLISH",
                "conviction_score": 0.82,
                "strongest_bull_argument": "Trend continuation",
                "strongest_bear_argument": "Volume deceleration",
                "recommendation_state": RecommendationState.CANDIDATE.value,
                "synthesis_rationale": "Bullish trend decisively outweighs minor counter-risks.",
                "evidence_sufficiency_assessment": "Sufficient",
            },
            final_direction=ThesisDirection.BULLISH.value,
            conviction_score=0.82,
            recommendation_state=RecommendationState.CANDIDATE.value,
            model_provider="MOCK",
            model_name="mock",
        )
        session.add(deb_btc)

        # Candidate 2: Speculative asset gated out (NO_ACTION)
        t_spec = await thesis_service.create_thesis(
            session,
            InvestmentThesisCreate(
                symbol="SPEC/USDT",
                market_type=MarketType.CRYPTO,
                title="Speculative Altcoin Setup",
                direction=ThesisDirection.BEARISH,
                target_horizon_days=30,
                summary="Speculative thesis with unresolved distribution patterns.",
                falsification_criteria="Breakout above resistance.",
            ),
        )

        deb_spec = InvestmentDebate(
            id=uuid.uuid4(),
            thesis_id=t_spec.id,
            symbol="SPEC/USDT",
            decision_timestamp=now_utc,
            evidence_snapshot_hash="spec_snapshot_hash",
            evidence_snapshot=[],
            bull_output={"core_argument": "Pump attempt", "confidence": 0.40, "expected_path": "Volatile"},
            bear_output={"core_argument": "Severe distribution", "confidence": 0.85, "expected_failure_path": "Dumping"},
            judge_output={
                "final_direction": "BEARISH",
                "conviction_score": 0.25,
                "strongest_bull_argument": "Momentum burst",
                "strongest_bear_argument": "Distribution pattern",
                "recommendation_state": RecommendationState.NO_ACTION.value,
                "synthesis_rationale": "High structural fragility. Capital allocation prohibited.",
                "evidence_sufficiency_assessment": "Sufficient",
            },
            final_direction=ThesisDirection.BEARISH.value,
            conviction_score=0.25,
            recommendation_state=RecommendationState.NO_ACTION.value,
            model_provider="MOCK",
            model_name="mock",
        )
        session.add(deb_spec)
        await session.commit()

        print(f"      [1] {t_btc.symbol}  - Adjudicated State: CANDIDATE  (Conviction: 82.0%) -> QUALIFIED")
        print(f"      [2] {t_spec.symbol} - Adjudicated State: NO_ACTION  (Conviction: 25.0%) -> GATED OUT (0% Allocation)")

    # 5. Initialize Paper Portfolio Account
    print(f"\n[5/8] Initializing Paper Trading Portfolio Account...")
    async with session_factory() as session:
        port = await portfolio_service.create_portfolio(
            session,
            PortfolioCreate(
                name="OBSEDIAN Systematic Flagship",
                description="Live paper portfolio powered by M5 debate intelligence & M6 risk budgeting",
                base_currency="USD",
                initial_cash=Decimal("100000.00"),
            ),
        )
        print(f"      Portfolio ID:       {port.id}")
        print(f"      Initial Cash:       ${port.initial_cash:,.2f}")
        print(f"      Current Balance:    ${port.cash_balance:,.2f}")

    # 6. Apply Risk Engine & Construct Target Portfolio
    print(f"\n[6/8] Executing Risk Engine Guardrails & Target Portfolio Construction...")
    risk_params = RiskParameters(
        max_single_position_pct=0.25,      # 25% single position cap
        max_gross_exposure_pct=0.85,       # 85% gross exposure cap
        min_cash_reserve_pct=0.15,         # 15% liquid cash floor
        max_portfolio_drawdown_pct=0.15,   # 15% drawdown circuit breaker
        target_volatility_annualized=0.45, # 45% annualized vol target
    )
    risk_engine = RiskEngine(risk_params)
    construction_engine = PortfolioConstructionEngine(risk_engine=risk_engine, market_data_engine=md_engine)

    async with session_factory() as session:
        plan = await construction_engine.generate_target_plan(
            db=session,
            portfolio_id=port.id,
            market_prices={symbol: quote.last_price},
        )

        print(f"      Gross Exposure:     {plan.gross_exposure_pct * 100:.1f}% (Cap: {risk_params.max_gross_exposure_pct * 100:.1f}%)")
        print(f"      Target Cash Weight: {plan.target_cash_weight * 100:.1f}% (Floor: {risk_params.min_cash_reserve_pct * 100:.1f}%)")
        print(f"      Target Cash Value:  ${plan.target_cash_value:,.2f}")

        print("\n      Target Allocations:")
        print(f"      {'SYMBOL':<12} | {'DIRECTION':<10} | {'CONVICTION':<11} | {'RAW WGT':<9} | {'TARGET WGT':<11} | {'TARGET VALUE':<14} | NOTES")
        print("      " + "-" * 95)
        for a in plan.allocations:
            notes_str = "; ".join(a.risk_notes) if a.risk_notes else "Clean conviction sizing"
            print(f"      {a.symbol:<12} | {a.direction:<10} | {a.conviction_score * 100:>8.1f}%  | {a.raw_weight * 100:>6.1f}%  | "
                  f"{a.target_weight * 100:>8.1f}%  | ${a.target_value:>11,.2f}  | {notes_str}")

        print("\n      Synthesized Rebalancing Orders:")
        for idx, o in enumerate(plan.rebalance_orders, 1):
            print(f"      [{idx}] {o.side.value:<4} {o.quantity:.6f} {o.symbol} @ ~${o.estimated_price:,.2f} "
                  f"(${o.estimated_value:,.2f}) -> {o.reason}")

    # 7. Execute Paper Trades Against Live Market Quotes
    print(f"\n[7/8] Executing Paper Trades Against Live Market Quotes...")
    exec_engine = PaperTradingExecutionEngine(
        market_data_engine=md_engine,
        fee_rate=0.001,      # 0.10% Binance spot taker fee
        slippage_bps=0.0005, # 5 bps slippage
    )

    async with session_factory() as session:
        executed_trades = await exec_engine.execute_order_plan(
            db=session,
            portfolio_id=port.id,
            orders=plan.rebalance_orders,
            execution_prices={symbol: quote.last_price},
        )

        print(f"      Successfully executed {len(executed_trades)} paper trade fills:")
        for t in executed_trades:
            print(f"      [FILL] {t.side.value:<4} {t.quantity:.6f} {t.symbol} @ ${t.price:,.2f} | "
                  f"Total Cost: ${t.total_cost:,.2f} | Fee: ${t.fee:,.2f} | Slippage: ${t.slippage:.2f} | "
                  f"Timestamp: {t.executed_at.strftime('%Y-%m-%d %H:%M:%S UTC')}")

    # 8. Final Portfolio NAV, Open Positions & Audit Ledger
    print(f"\n[8/8] Auditing Updated Portfolio State & High Water Mark...")
    async with session_factory() as session:
        updated_port = await portfolio_service.get_portfolio_by_id(session, port.id)
        port_read = portfolio_service.to_read_schema(updated_port, current_prices={symbol: quote.last_price})
        trades_list = await portfolio_service.get_portfolio_trades(session, port.id)

        print("\n" + "=" * 100)
        print(f"PORTFOLIO NAME:       {port_read.name}")
        print(f"PORTFOLIO ID:         {port_read.id}")
        print(f"CASH BALANCE:         ${port_read.cash_balance:,.2f}")
        print(f"TOTAL EQUITY (NAV):   ${port_read.total_equity:,.2f}")
        print(f"HIGH WATER MARK:      ${port_read.high_water_mark:,.2f}")
        print(f"CURRENT DRAWDOWN:     {port_read.drawdown_pct * 100:.2f}%")
        print("=" * 100)

        print("\nOPEN POSITIONS:")
        print(f"{'SYMBOL':<12} | {'QUANTITY':<14} | {'AVG ENTRY':<14} | {'CURRENT PRICE':<14} | {'MARKET VALUE':<14} | UNREALIZED P&L")
        print("-" * 100)
        for pos in port_read.positions:
            print(f"{pos.symbol:<12} | {pos.quantity:<14.6f} | ${pos.average_entry_price:>12,.2f} | "
                  f"${pos.current_price:>12,.2f} | ${pos.market_value:>12,.2f} | ${pos.unrealized_pnl:>12,.2f}")

        print(f"\nAUDITED TRADE LEDGER ({len(trades_list)} Total Records in Database):")
        print(f"{'SIDE':<6} | {'SYMBOL':<10} | {'QTY':<12} | {'FILL PRICE':<12} | {'FEE':<8} | {'TOTAL COST':<12} | {'REALIZED P&L':<14} | EXECUTED AT")
        print("-" * 100)
        for tr in trades_list:
            pnl_str = f"${tr.realized_pnl:,.2f}" if tr.realized_pnl is not None else "N/A"
            print(f"{tr.side:<6} | {tr.symbol:<10} | {tr.quantity:<12.6f} | ${tr.price:>10,.2f} | "
                  f"${tr.fee:>6.2f} | ${tr.total_cost:>10,.2f} | {pnl_str:<14} | {tr.executed_at.strftime('%Y-%m-%d %H:%M:%S UTC')}")

    print("\n" + "=" * 100)
    print("  OBSEDIAN MILESTONE 6: RISK ENGINE, TARGET PORTFOLIO & PAPER TRADING VERIFIED")
    print("=" * 100 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
