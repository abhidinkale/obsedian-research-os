from __future__ import annotations
from decimal import Decimal
from typing import List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.schemas.market_making import (
    OrderBookDepth,
    MarketMakingQuote,
    BasketComponent,
    BasketArbitrageOpportunity,
    GuardianRiskAssessment,
    SimulationConfig,
    SimulationSummary,
)
from app.engines.market_making import (
    fair_value_engine,
    basket_arbitrage_engine,
    guardian_agent,
    market_making_simulator,
)
from app.engines.market_making.adr_arbitrage import (
    adr_arbitrage_engine,
    ADRArbitrageOpportunity,
)

router = APIRouter(prefix="/market-making", tags=["High-Frequency Market Making & Arbitrage"])


class QuoteGenerationRequest(BaseModel):
    book: OrderBookDepth
    current_inventory: Decimal = Decimal("0")
    inventory_limit: Decimal = Decimal("5.0")
    target_spread_bps: Optional[float] = None
    order_quantity: Optional[Decimal] = None
    tick_size: Decimal = Decimal("0.01")
    risk_aversion: Optional[float] = None
    volatility: Optional[float] = None


class BasketArbitrageRequest(BaseModel):
    basket_symbol: str
    basket_market_price: Decimal = Field(..., gt=0)
    components: List[BasketComponent]
    recommended_quantity: Decimal = Decimal("1.0")
    custom_threshold_bps: Optional[float] = None


class ADRArbitrageRequest(BaseModel):
    local_symbol: str
    adr_symbol: str
    local_price: Decimal = Field(..., gt=0)
    adr_price: Decimal = Field(..., gt=0)
    conversion_ratio: Decimal = Field(default=Decimal("1.0"), gt=0)
    custom_threshold_bps: Optional[float] = None


class GuardianAssessmentRequest(BaseModel):
    symbol: str
    current_inventory: Decimal = Decimal("0")
    inventory_limit: Decimal = Decimal("5.0")
    recent_adverse_selection_bps: float = 0.0
    current_volatility_pct: float = 1.0
    consecutive_one_sided_fills: int = 0


@router.post(
    "/quote",
    response_model=MarketMakingQuote,
    summary="Compute Avellaneda-Stoikov Market Making Quote",
    description="Calculates optimal two-sided market making quotes (bid/ask) centered around reservation/fair price with inventory-skew adjustment.",
)
async def generate_quote(request: QuoteGenerationRequest) -> MarketMakingQuote:
    try:
        return fair_value_engine.generate_quote(
            book=request.book,
            current_inventory=request.current_inventory,
            inventory_limit=request.inventory_limit,
            target_spread_bps=request.target_spread_bps,
            order_quantity=request.order_quantity,
            tick_size=request.tick_size,
            risk_aversion=request.risk_aversion,
            volatility=request.volatility,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/basket-arbitrage",
    response_model=BasketArbitrageOpportunity,
    summary="Evaluate Jane Street Basket / ETF Arbitrage",
    description="Detects mispricing between an ETF/basket asset and the net asset value of its underlying constituents.",
)
async def evaluate_basket_arbitrage(request: BasketArbitrageRequest) -> BasketArbitrageOpportunity:
    try:
        return basket_arbitrage_engine.evaluate_arbitrage(
            basket_symbol=request.basket_symbol,
            basket_market_price=request.basket_market_price,
            components=request.components,
            recommended_quantity=request.recommended_quantity,
            custom_threshold_bps=request.custom_threshold_bps,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/adr-arbitrage",
    response_model=ADRArbitrageOpportunity,
    summary="Evaluate Jane Street ADR / Dual-Listing Arbitrage",
    description="Detects dual-listing mispricings between an ADR / secondary cross-venue asset and its local primary underlying asset.",
)
async def evaluate_adr_arbitrage(request: ADRArbitrageRequest) -> ADRArbitrageOpportunity:
    try:
        return adr_arbitrage_engine.evaluate_arbitrage(
            local_symbol=request.local_symbol,
            adr_symbol=request.adr_symbol,
            local_price=request.local_price,
            adr_price=request.adr_price,
            conversion_ratio=request.conversion_ratio,
            custom_threshold_bps=request.custom_threshold_bps,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/guardian/assess",
    response_model=GuardianRiskAssessment,
    summary="Run 24/7 Agentic Guardian Risk Audit",
    description="Audits adverse selection, inventory utilization, and volatility regimes to trigger circuit-breaker kill switches.",
)
async def assess_guardian_risk(request: GuardianAssessmentRequest) -> GuardianRiskAssessment:
    try:
        return guardian_agent.assess_risk(
            symbol=request.symbol,
            current_inventory=request.current_inventory,
            inventory_limit=request.inventory_limit,
            recent_adverse_selection_bps=request.recent_adverse_selection_bps,
            current_volatility_pct=request.current_volatility_pct,
            consecutive_one_sided_fills=request.consecutive_one_sided_fills,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/simulate",
    response_model=SimulationSummary,
    summary="Run Electronic Trading Challenge Simulation",
    description="Executes a high-frequency market making simulation against stochastic order books and external order flow.",
)
async def run_simulation(config: SimulationConfig) -> SimulationSummary:
    try:
        return market_making_simulator.run_simulation(config=config)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
