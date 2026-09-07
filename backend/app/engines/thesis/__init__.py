"""
10. Investment Memory & Thesis Engine
Maintains living investment theses, validation checklists, and falsification triggers.
"""
from typing import Protocol, Dict, Any
from app.schemas.thesis import InvestmentThesisRead

class ThesisEngineProtocol(Protocol):
    async def record_thesis(self, thesis_data: Dict[str, Any]) -> InvestmentThesisRead: ...
