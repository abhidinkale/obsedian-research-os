"""
Milestone 7: Autonomous Surveillance & Orchestration Engine
Continuous market data polling, automated thesis falsification, debate triggering, and risk rebalancing.
"""
from app.engines.surveillance.watchdog import (
    FalsificationWatchdog,
    falsification_watchdog,
)
from app.engines.surveillance.orchestrator import (
    SurveillanceOrchestrator,
    surveillance_orchestrator,
)

__all__ = [
    "FalsificationWatchdog",
    "falsification_watchdog",
    "SurveillanceOrchestrator",
    "surveillance_orchestrator",
]
