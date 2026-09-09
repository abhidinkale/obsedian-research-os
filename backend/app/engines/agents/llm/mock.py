from __future__ import annotations
import uuid
from typing import List
from app.engines.agents.llm.base import BaseLLMProvider
from app.schemas.debate import (
    DebateContext,
    BullCase,
    BearCase,
    JudgeSynthesis,
    RecommendationState,
)
from app.schemas.evidence import EvidencePolarity
from app.schemas.thesis import ThesisDirection


class MockLLMProvider(BaseLLMProvider):
    """
    Deterministic, evidence-grounded Mock LLM Provider for Milestone 5.
    Guarantees strict auditability, zero external network dependency, and
    100% adherence to evidence-grounding constraints during tests and local runs.
    """

    def __init__(self, model_name: str = "mock-analyst-v1"):
        super().__init__(model_name=model_name)

    @property
    def provider_name(self) -> str:
        return "MOCK"

    async def generate_bull_case(self, context: DebateContext) -> BullCase:
        """
        Synthesizes an authentic, strongly-grounded Bull case from supporting snapshot evidence.
        """
        supporting_ev = [
            e for e in context.evidence_snapshot
            if e.polarity == EvidencePolarity.SUPPORTING.value
        ]
        neutral_ev = [
            e for e in context.evidence_snapshot
            if e.polarity == EvidencePolarity.NEUTRAL.value
        ]

        sup_ids = [uuid.UUID(str(e.id)) for e in supporting_ev]
        sup_titles = [f"'{e.title}' ({e.source})" for e in supporting_ev[:3]]

        core_msg = (
            f"Bullish investment thesis for {context.symbol} across {context.investment_horizon_days}d horizon: "
            f"Grounding on {len(supporting_ev)} verified supporting factor signals indicating sustained momentum "
            f"and trend alignment. Primary catalysts: " + (", ".join(sup_titles) if sup_titles else "Baseline trend support.")
        )

        catalysts = [
            f"Continuation of multi-period trend confirmed by {e.title}" for e in supporting_ev[:2]
        ]
        if not catalysts:
            catalysts.append(f"Technical mean-reversion bounce toward equilibrium for {context.symbol}")

        expected_path = (
            f"Accumulation phase consolidating current levels followed by upward expansion over "
            f"{context.investment_horizon_days} days targeting continuation of the dominant cycle."
        )

        risks = [
            "Unexpected loss of volume liquidity leading to failed breakout.",
            "Broader macroeconomic contagion or sudden risk-off market regime.",
        ]

        assumptions = [
            "Current support structure holds without severe systemic shocks.",
            "Institutional liquidity participation remains stable over the horizon.",
        ]

        confidence = 0.82 if supporting_ev else 0.50

        falsifications = [
            f"Daily close below key baseline moving averages.",
            f"Breakdown of volume accumulation slope into distribution.",
        ]

        distinctions = {
            "evidence": [f"{e.title} [ID: {e.id}]" for e in supporting_ev[:4]],
            "inference": [
                f"Trend alignment indicates persistent institutional absorption of {context.symbol}.",
                "Momentum oscillators suggest favorable risk/reward on pullbacks.",
            ],
            "assumption": assumptions,
            "uncertainty": [
                "Duration of consolidation before next leg of upside expansion.",
            ],
        }

        return BullCase(
            core_argument=core_msg,
            supporting_evidence_ids=sup_ids,
            catalysts=catalysts,
            expected_path=expected_path,
            risks_to_bull_case=risks,
            assumptions=assumptions,
            confidence=confidence,
            falsification_conditions=falsifications,
            distinctions=distinctions,
        )

    async def generate_bear_case(self, context: DebateContext) -> BearCase:
        """
        Synthesizes a rigorous, strongly-grounded Bear counter-thesis from contradicting snapshot evidence.
        Actively challenges the long thesis rather than simply inverting the Bull argument.
        """
        contradicting_ev = [
            e for e in context.evidence_snapshot
            if e.polarity == EvidencePolarity.CONTRADICTING.value
        ]

        con_ids = [uuid.UUID(str(e.id)) for e in contradicting_ev]
        con_titles = [f"'{e.title}' ({e.source})" for e in contradicting_ev[:3]]

        core_msg = (
            f"Bearish counter-thesis for {context.symbol}: Critical vulnerabilities identified across "
            f"{len(contradicting_ev)} negative divergence signals. Upside potential is heavily constrained by "
            f"structural friction: " + (", ".join(con_titles) if con_titles else "Negative momentum deceleration.")
        )

        downside_catalysts = [
            f"Accelerating negative divergence confirmed by {e.title}" for e in contradicting_ev[:2]
        ]
        if not downside_catalysts:
            downside_catalysts.append(f"Momentum exhaustion and rejection at local resistance levels")

        failure_path = (
            f"Failed breakout attempt creates bull trap, triggering stop-loss cascades and re-testing "
            f"lower liquidity support over the {context.investment_horizon_days}d horizon."
        )

        risks = [
            "Aggressive macro liquidity injection abruptly nullifying technical divergence.",
            "Short squeeze forcing rapid upward price re-evaluation.",
        ]

        assumptions = [
            "Negative momentum signals reflect genuine distribution rather than temporary noise.",
            "Overhead supply resistance remains active.",
        ]

        confidence = 0.78 if contradicting_ev else 0.45

        falsifications = [
            f"Sustained breakout above resistance invalidating distribution structure.",
            f"Resolution of negative momentum divergence into fresh bullish expansion.",
        ]

        distinctions = {
            "evidence": [f"{e.title} [ID: {e.id}]" for e in contradicting_ev[:4]],
            "inference": [
                f"Negative divergence signals exhaustion in buyer commitment for {context.symbol}.",
                "Risk of sharp downside repricing exceeds asymmetric upside payoff.",
            ],
            "assumption": assumptions,
            "uncertainty": [
                "Exact timing and catalyst for downside acceleration.",
            ],
        }

        return BearCase(
            core_argument=core_msg,
            contradicting_evidence_ids=con_ids,
            downside_catalysts=downside_catalysts,
            expected_failure_path=failure_path,
            risks_to_bear_case=risks,
            assumptions=assumptions,
            confidence=confidence,
            falsification_conditions=falsifications,
            distinctions=distinctions,
        )

    async def generate_judge_synthesis(
        self,
        context: DebateContext,
        bull_case: BullCase,
        bear_case: BearCase,
    ) -> JudgeSynthesis:
        """
        Synthesizes the adversarial debate between Bull and Bear analysts into an impartial judgment.
        """
        # Determine decisive evidence from cited IDs
        decisive_ids: List[uuid.UUID] = []
        if bull_case.supporting_evidence_ids:
            decisive_ids.extend(bull_case.supporting_evidence_ids[:2])
        if bear_case.contradicting_evidence_ids:
            decisive_ids.extend(bear_case.contradicting_evidence_ids[:2])

        # Mathematical conviction weighing
        bull_weight = len(bull_case.supporting_evidence_ids) * bull_case.confidence
        bear_weight = len(bear_case.contradicting_evidence_ids) * bear_case.confidence
        total_weight = bull_weight + bear_weight

        if total_weight > 1e-9:
            conviction = round(float(bull_weight / total_weight), 4)
        else:
            conviction = 0.50

        # Determine direction and recommendation state
        if conviction >= 0.58:
            direction = ThesisDirection.BULLISH
            state = RecommendationState.CANDIDATE if conviction >= 0.70 else RecommendationState.WATCH
        elif conviction <= 0.42:
            direction = ThesisDirection.BEARISH
            state = RecommendationState.NO_ACTION
        else:
            direction = ThesisDirection.NEUTRAL
            state = RecommendationState.WATCH

        key_agreements = [
            f"Both analysts acknowledge {context.symbol} is at a critical regime juncture across {context.investment_horizon_days}d horizon.",
            "Both recognize overhead resistance and volume dynamics as pivotal inflection determinants.",
        ]

        key_disagreements = [
            f"Bull analyst views consolidation as constructive accumulation; Bear analyst interprets it as momentum exhaustion and distribution.",
            f"Bull emphasizes trend continuation signals; Bear emphasizes divergence and breakdown risks.",
        ]

        unresolved_questions = [
            f"Will institutional volume expand to absorb overhead supply or fail at resistance?",
            f"Does macro market liquidity support higher valuation multiples over {context.investment_horizon_days} days?",
        ]

        rationale = (
            f"Judicial synthesis for {context.symbol}: Evaluated {len(bull_case.supporting_evidence_ids)} Bull evidence citations "
            f"vs {len(bear_case.contradicting_evidence_ids)} Bear counter-citations. Final resolution: {direction.value} conviction "
            f"({conviction * 100:.1f}%), resulting in recommendation state {state.value}. "
            f"Decisive evidence confirms {direction.value} stance while maintaining explicit risk guardrails."
        )

        sufficiency = (
            f"Evidence snapshot contains {len(context.evidence_snapshot)} verified items with complete provenance. "
            f"Evidence corpus is sufficiently robust for directional adjudication with zero ungrounded claims."
        )

        return JudgeSynthesis(
            final_direction=direction,
            conviction_score=conviction,
            strongest_bull_argument=bull_case.core_argument,
            strongest_bear_argument=bear_case.core_argument,
            key_agreements=key_agreements,
            key_disagreements=key_disagreements,
            unresolved_questions=unresolved_questions,
            decisive_evidence_ids=decisive_ids,
            key_risks=bear_case.risks_to_bear_case + bull_case.risks_to_bull_case,
            catalysts=bull_case.catalysts + bear_case.downside_catalysts,
            invalidation_conditions=bull_case.falsification_conditions + bear_case.falsification_conditions,
            recommendation_state=state,
            synthesis_rationale=rationale,
            evidence_sufficiency_assessment=sufficiency,
        )
