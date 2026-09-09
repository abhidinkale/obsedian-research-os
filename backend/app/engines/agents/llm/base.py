from __future__ import annotations
from abc import ABC, abstractmethod
from app.schemas.debate import DebateContext, BullCase, BearCase, JudgeSynthesis


class BaseLLMProvider(ABC):
    """
    Abstract interface for LLM reasoning providers.
    Decouples multi-agent investment reasoning from specific model vendors.
    """

    def __init__(self, model_name: str = "default-model"):
        self.model_name = model_name

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Returns the canonical provider identifier (e.g. MOCK, OPENAI, GEMINI)."""
        pass

    @abstractmethod
    async def generate_bull_case(self, context: DebateContext) -> BullCase:
        """
        Constructs the strongest defensible bullish thesis defense using exclusively
        the provided immutable DebateContext.
        """
        pass

    @abstractmethod
    async def generate_bear_case(self, context: DebateContext) -> BearCase:
        """
        Constructs a rigorous downside critique and counter-thesis using exclusively
        the provided immutable DebateContext.
        """
        pass

    @abstractmethod
    async def generate_judge_synthesis(
        self,
        context: DebateContext,
        bull_case: BullCase,
        bear_case: BearCase,
    ) -> JudgeSynthesis:
        """
        Synthesizes the adversarial debate between Bull and Bear analysts into an
        impartial revised thesis assessment and recommendation.
        """
        pass
