"""
7. Portfolio & Execution Engine
Synthesizes candidate theses into risk-budgeted target portfolios and executes paper trades.
"""
from app.engines.portfolio.construction import (
    PortfolioConstructionEngine,
    portfolio_construction_engine,
)
from app.engines.portfolio.execution import (
    PaperTradingExecutionEngine,
    paper_trading_execution_engine,
)
from app.engines.portfolio.service import (
    PortfolioService,
    portfolio_service,
)

__all__ = [
    "PortfolioConstructionEngine",
    "portfolio_construction_engine",
    "PaperTradingExecutionEngine",
    "paper_trading_execution_engine",
    "PortfolioService",
    "portfolio_service",
]
