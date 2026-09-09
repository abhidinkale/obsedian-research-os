from __future__ import annotations
import uuid
import math
from decimal import Decimal
from datetime import datetime, timezone
from typing import List, Dict, Optional, Tuple, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

import asyncio
from app.models.portfolio import PaperPortfolio, PaperPosition
from app.models.thesis import InvestmentThesis
from app.models.debate import InvestmentDebate
from app.schemas.market import MarketType, OrderSide, OrderType
from app.schemas.thesis import InvestmentThesisRead, ThesisStatus, ThesisDirection
from app.schemas.debate import RecommendationState
from app.schemas.risk import (
    RiskParameters,
    TargetAllocationItem,
    PaperOrderPlan,
    TargetPortfolioPlan,
)
from app.engines.risk.engine import RiskEngine
from app.engines.thesis.service import thesis_service
from app.engines.agents.debate.service import debate_service
from app.engines.market_data.engine import MarketDataEngine


class PortfolioConstructionEngine:
    """
    Constructs risk-budgeted target portfolios from M5 debate-adjudicated candidate theses:
    - Filters CANDIDATE recommendations (gating out NO_ACTION and WATCH)
    - Applies RiskEngine exposure, concentration, and circuit-breaker constraints
    - Computes rebalancing delta against current PaperPortfolio holdings
    - Emits actionable PaperOrderPlan items
    """

    def __init__(
        self,
        risk_engine: Optional[RiskEngine] = None,
        market_data_engine: Optional[MarketDataEngine] = None,
    ):
        self.risk_engine = risk_engine or RiskEngine()
        self.market_data_engine = market_data_engine or MarketDataEngine()

    async def get_latest_candidate_theses(
        self,
        db: AsyncSession,
    ) -> List[Tuple[InvestmentThesisRead, Optional[float]]]:
        """
        Retrieves all active investment theses and verifies M5 Judge CANDIDATE recommendation.
        Returns: List of (thesis_read, estimated_annualized_volatility)
        """
        # Fetch active theses
        stmt = select(InvestmentThesis).where(InvestmentThesis.status == ThesisStatus.ACTIVE.value)
        active_orm = (await db.execute(stmt)).scalars().all()

        candidates: List[Tuple[InvestmentThesisRead, Optional[float]]] = []

        for t_orm in active_orm:
            thesis_read = thesis_service.to_read_schema(t_orm)

            # Check latest debate for candidate status
            latest_debate = await debate_service.get_latest_debate_for_thesis(db, thesis_read.id)
            if not latest_debate:
                # No debate conducted yet; cannot be allocated capital
                continue

            # Candidate Gating: Must be explicitly CANDIDATE
            if latest_debate.recommendation_state != RecommendationState.CANDIDATE.value:
                continue

            # Estimate asset volatility if market data is available
            asset_vol = await self._estimate_asset_volatility(thesis_read.symbol, thesis_read.market_type)
            candidates.append((thesis_read, asset_vol))

        return candidates

    async def _estimate_asset_volatility(
        self,
        symbol: str,
        market_type: MarketType,
    ) -> Optional[float]:
        """Estimates annualized volatility using historical daily closes if available."""
        try:
            from app.schemas.market_data import Timeframe
            bars = await asyncio.wait_for(
                self.market_data_engine.get_historical_bars(
                    symbol=symbol,
                    market_type=market_type,
                    timeframe=Timeframe.D1,
                    limit=30,
                ),
                timeout=1.5,
            )
            if len(bars) >= 10:
                closes = [float(b.close) for b in bars]
                log_returns = [
                    math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))
                ]
                mean_ret = sum(log_returns) / len(log_returns)
                var = sum((r - mean_ret) ** 2 for r in log_returns) / (len(log_returns) - 1)
                daily_vol = math.sqrt(var)
                # Annualize (crypto 365 days, equities 252 days)
                annual_factor = 365.0 if market_type == MarketType.CRYPTO else 252.0
                return daily_vol * math.sqrt(annual_factor)
        except Exception:
            pass
        return 0.50  # sensible default baseline for crypto

    async def generate_target_plan(
        self,
        db: AsyncSession,
        portfolio_id: uuid.UUID,
        override_candidates: Optional[List[Tuple[InvestmentThesisRead, Optional[float]]]] = None,
        market_prices: Optional[Dict[str, Decimal]] = None,
    ) -> TargetPortfolioPlan:
        """
        Synthesizes a complete TargetPortfolioPlan for a given paper portfolio.
        """
        # 1. Fetch PaperPortfolio and positions
        stmt = select(PaperPortfolio).where(PaperPortfolio.id == portfolio_id)
        portfolio_orm = (await db.execute(stmt)).scalars().first()
        if not portfolio_orm:
            raise ValueError(f"PaperPortfolio {portfolio_id} not found.")

        current_prices = market_prices or {}

        # 2. Compute current total equity
        pos_market_value = Decimal("0.00")
        current_holdings: Dict[str, PaperPosition] = {}

        for pos in portfolio_orm.positions:
            current_holdings[pos.symbol] = pos
            price = current_prices.get(pos.symbol, pos.current_price)
            pos.current_price = price
            pos_val = pos.quantity * price
            pos_market_value += pos_val

        total_equity = portfolio_orm.cash_balance + pos_market_value
        hwm = max(portfolio_orm.high_water_mark, total_equity)

        # Update high water mark
        portfolio_orm.high_water_mark = hwm

        # 3. Ingest candidate theses
        candidates = override_candidates
        if candidates is None:
            candidates = await self.get_latest_candidate_theses(db)

        # 4. Compute risk-constrained allocations
        allocations, target_cash_w, target_cash_val, risk_summary = self.risk_engine.compute_allocations(
            candidate_theses=candidates,
            total_equity=total_equity,
            high_water_mark=hwm,
        )

        # 5. Compute Rebalancing Orders (Delta = Target - Current)
        rebalance_orders: List[PaperOrderPlan] = []
        target_map: Dict[str, TargetAllocationItem] = {a.symbol: a for a in allocations}
        min_trade_threshold = Decimal("10.00")  # avoid friction on microscopic churn

        # Check existing positions to rebalance or liquidate
        for sym, pos in current_holdings.items():
            price = current_prices.get(sym, pos.current_price)
            if price <= Decimal("0.00"):
                continue

            current_val = pos.quantity * price
            target_alloc = target_map.get(sym)

            if target_alloc is None or target_alloc.target_weight <= 0.0:
                # Fully liquidate position no longer in candidate targets
                if pos.quantity > Decimal("0.00"):
                    rebalance_orders.append(
                        PaperOrderPlan(
                            symbol=sym,
                            market_type=MarketType(pos.market_type),
                            side=OrderSide.SELL,
                            order_type=OrderType.MARKET,
                            quantity=pos.quantity,
                            estimated_price=price,
                            estimated_value=current_val,
                            thesis_id=None,
                            reason="Liquidate holding: no active CANDIDATE thesis",
                        )
                    )
            else:
                # Adjust existing position
                delta_val = target_alloc.target_value - current_val
                if abs(delta_val) >= min_trade_threshold:
                    if delta_val > 0:
                        qty = Decimal(str(round(float(delta_val / price), 8)))
                        if qty > Decimal("0.00"):
                            rebalance_orders.append(
                                PaperOrderPlan(
                                    symbol=sym,
                                    market_type=target_alloc.market_type,
                                    side=OrderSide.BUY,
                                    order_type=OrderType.MARKET,
                                    quantity=qty,
                                    estimated_price=price,
                                    estimated_value=delta_val,
                                    thesis_id=target_alloc.thesis_id,
                                    reason=f"Increase weight to target {target_alloc.target_weight * 100:.1f}%",
                                )
                            )
                    else:
                        sell_val = abs(delta_val)
                        qty = min(pos.quantity, Decimal(str(round(float(sell_val / price), 8))))
                        if qty > Decimal("0.00"):
                            rebalance_orders.append(
                                PaperOrderPlan(
                                    symbol=sym,
                                    market_type=target_alloc.market_type,
                                    side=OrderSide.SELL,
                                    order_type=OrderType.MARKET,
                                    quantity=qty,
                                    estimated_price=price,
                                    estimated_value=sell_val,
                                    thesis_id=target_alloc.thesis_id,
                                    reason=f"Trim weight to target {target_alloc.target_weight * 100:.1f}%",
                                )
                            )

        # Check new targets not currently in portfolio
        for a in allocations:
            if a.symbol not in current_holdings and a.target_weight > 0.0 and a.target_value >= min_trade_threshold:
                price = current_prices.get(a.symbol)
                if price is None:
                    # Look up latest quote
                    try:
                        q = await asyncio.wait_for(
                            self.market_data_engine.get_latest_quote(a.symbol, a.market_type),
                            timeout=1.5,
                        )
                        price = q.last_price
                    except Exception:
                        price = Decimal("1.00")

                if price > Decimal("0.00"):
                    qty = Decimal(str(round(float(a.target_value / price), 8)))
                    if qty > Decimal("0.00"):
                        rebalance_orders.append(
                            PaperOrderPlan(
                                symbol=a.symbol,
                                market_type=a.market_type,
                                side=OrderSide.BUY,
                                order_type=OrderType.MARKET,
                                quantity=qty,
                                estimated_price=price,
                                estimated_value=a.target_value,
                                thesis_id=a.thesis_id,
                                reason=f"Initial allocation to target weight {a.target_weight * 100:.1f}%",
                            )
                        )

        now_utc = datetime.now(timezone.utc)
        return TargetPortfolioPlan(
            portfolio_id=portfolio_id,
            decision_timestamp=now_utc,
            total_equity=total_equity,
            current_cash=portfolio_orm.cash_balance,
            target_cash_value=target_cash_val,
            target_cash_weight=target_cash_w,
            gross_exposure_pct=float(risk_summary.get("gross_exposure_pct", 0.0)),
            allocations=allocations,
            rebalance_orders=rebalance_orders,
            risk_summary=risk_summary,
        )


portfolio_construction_engine = PortfolioConstructionEngine()
