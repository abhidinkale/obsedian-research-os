from __future__ import annotations
from fastapi import APIRouter
from app.api.v1.endpoints import health, markets, market_data, backtest, quant, evidence, thesis, debate, portfolios, surveillance, market_making

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(markets.router, tags=["Markets"])
api_router.include_router(market_data.router, tags=["Market Data Engine"])
api_router.include_router(backtest.router, tags=["Backtesting Engine"])
api_router.include_router(quant.router, tags=["Quant Signal Engine"])
api_router.include_router(evidence.router, tags=["Research Evidence Layer"])
api_router.include_router(thesis.router, tags=["Investment Thesis Engine"])
api_router.include_router(debate.router, tags=["Bull/Bear Investment Debate Engine"])
api_router.include_router(portfolios.router, tags=["Portfolio & Risk Engine"])
api_router.include_router(surveillance.router, tags=["Autonomous Surveillance & Orchestrator"])
api_router.include_router(market_making.router, tags=["High-Frequency Market Making & Arbitrage"])
