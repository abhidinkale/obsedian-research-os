"""
11. Decision Ledger
Immutable audit trail recording all agent arguments, risk approvals, and simulated trade transactions.
"""
from typing import Protocol, Dict, Any
from app.schemas.ledger import DecisionLedgerRead

class DecisionLedgerProtocol(Protocol):
    async def append_event(self, action: str, actor: str, payload: Dict[str, Any]) -> DecisionLedgerRead: ...
