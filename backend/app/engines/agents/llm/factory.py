from __future__ import annotations
from typing import Optional
from app.core.config import settings
from app.engines.agents.llm.base import BaseLLMProvider
from app.engines.agents.llm.mock import MockLLMProvider


class LLMProviderFactory:
    """
    Factory resolving configured LLM reasoning providers.
    Ensures model configuration remains decoupled from business logic.
    """

    @classmethod
    def get_provider(
        cls,
        provider_name: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> BaseLLMProvider:
        prov = (provider_name or settings.LLM_PROVIDER or "MOCK").upper().strip()
        model = model_name or settings.LLM_MODEL or "mock-analyst-v1"

        if prov == "MOCK":
            return MockLLMProvider(model_name=model)
        else:
            # Fallback to MockLLMProvider if unsupported vendor or offline
            return MockLLMProvider(model_name=model)
