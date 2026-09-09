from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.debate import InvestmentDebate
from app.models.thesis import InvestmentThesis, ThesisEvidenceLink
from app.schemas.debate import (
    DebateContext,
    BullCase,
    BearCase,
    JudgeSynthesis,
    InvestmentDebateRead,
    RecommendationState,
    compute_evidence_snapshot_hash,
)
from app.schemas.evidence import ResearchEvidenceResponse
from app.schemas.market import MarketType
from app.schemas.thesis import ThesisDirection
from app.engines.thesis.service import thesis_service
from app.engines.research.evidence_service import evidence_service
from app.engines.agents.llm.factory import LLMProviderFactory
from app.engines.agents.debate.auditor import DebateAuditor


class DebateService:
    """
    Orchestration service for the Multi-Agent Investment Debate Engine.
    Enforces parallel agent isolation, evidence grounding, deterministic audit,
    and persistent debate record creation.
    """

    @staticmethod
    def to_read_schema(debate: InvestmentDebate) -> InvestmentDebateRead:
        """Converts an ORM InvestmentDebate instance into a validated Pydantic schema."""
        return InvestmentDebateRead(
            id=debate.id,
            thesis_id=debate.thesis_id,
            symbol=debate.symbol,
            decision_timestamp=debate.decision_timestamp,
            evidence_snapshot_hash=debate.evidence_snapshot_hash,
            evidence_snapshot=debate.evidence_snapshot,
            bull_output=BullCase.model_validate(debate.bull_output),
            bear_output=BearCase.model_validate(debate.bear_output),
            judge_output=JudgeSynthesis.model_validate(debate.judge_output),
            final_direction=ThesisDirection(debate.final_direction),
            conviction_score=debate.conviction_score,
            recommendation_state=debate.recommendation_state,
            model_provider=debate.model_provider,
            model_name=debate.model_name,
            prompt_version=debate.prompt_version,
            token_cost_metadata=debate.token_cost_metadata,
            created_at=debate.created_at,
        )

    async def build_debate_context(
        self,
        db: AsyncSession,
        thesis_id: uuid.UUID,
        decision_time: Optional[datetime] = None,
    ) -> DebateContext:
        """
        Builds the canonical, immutable DebateContext snapshot for a target thesis.
        """
        thesis_orm = await thesis_service.get_thesis_by_id(db, thesis_id)
        if not thesis_orm:
            raise ValueError(f"Investment thesis '{thesis_id}' not found.")

        thesis_read = thesis_service.to_read_schema(thesis_orm)
        dec_ts = decision_time or datetime.now(timezone.utc)

        # Gather evidence items linked to thesis
        evidence_snapshot: List[ResearchEvidenceResponse] = []
        quant_signals: Dict[str, Any] = {}

        for link in thesis_orm.evidence_links or []:
            if link.evidence:
                ev_resp = evidence_service.to_response_schema(link.evidence)
                # Ensure evidence occurred on or before decision timestamp
                if ev_resp.event_timestamp <= dec_ts:
                    evidence_snapshot.append(ev_resp)
                    if ev_resp.evidence_type == "QUANT_SIGNAL" and ev_resp.quantitative_value is not None:
                        quant_signals[ev_resp.title] = {
                            "value": float(ev_resp.quantitative_value),
                            "polarity": ev_resp.polarity.value,
                            "confidence": ev_resp.confidence,
                        }

        # If no linked evidence attached directly, query latest active evidence for symbol
        if not evidence_snapshot:
            from app.schemas.evidence import EvidenceFilterParams
            ev_models = await evidence_service.query_evidence(
                db,
                EvidenceFilterParams(
                    symbol=thesis_orm.symbol,
                    end_time=dec_ts,
                    limit=30,
                ),
            )
            for m in ev_models:
                ev_resp = evidence_service.to_response_schema(m)
                evidence_snapshot.append(ev_resp)
                if ev_resp.evidence_type == "QUANT_SIGNAL" and ev_resp.quantitative_value is not None:
                    quant_signals[ev_resp.title] = {
                        "value": float(ev_resp.quantitative_value),
                        "polarity": ev_resp.polarity.value,
                        "confidence": ev_resp.confidence,
                    }

        if not evidence_snapshot:
            raise ValueError(
                f"Cannot conduct debate for {thesis_orm.symbol}: No evidence available on or before {dec_ts.isoformat()}."
            )

        snapshot_hash = compute_evidence_snapshot_hash(evidence_snapshot)

        return DebateContext(
            thesis_id=thesis_orm.id,
            symbol=thesis_orm.symbol,
            market_type=MarketType(thesis_orm.market_type),
            decision_timestamp=dec_ts,
            investment_horizon_days=thesis_orm.target_horizon_days,
            evidence_snapshot=evidence_snapshot,
            evidence_snapshot_hash=snapshot_hash,
            current_quant_signals=quant_signals,
            current_thesis=thesis_read,
            market_context={
                "symbol": thesis_orm.symbol,
                "evidence_count": len(evidence_snapshot),
                "thesis_status": thesis_orm.status,
            },
            model_metadata={
                "engine": "OBSEDIAN_M5_DEBATE",
                "version": "1.0",
            },
        )

    async def start_debate(
        self,
        db: AsyncSession,
        thesis_id: uuid.UUID,
        model_provider: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> InvestmentDebate:
        """
        Executes a complete multi-agent debate session:
        1. Generates immutable DebateContext snapshot.
        2. Bull Analyst reasons independently (sees ONLY context).
        3. Bear Analyst reasons independently (sees ONLY context, NO Bull output).
        4. DebateAuditor audits Bull & Bear outputs for evidence grounding.
        5. Judge receives context, Bull output, and Bear output, and adjudicates.
        6. DebateAuditor audits Judge synthesis.
        7. Persists immutable InvestmentDebate record.
        8. Updates thesis conviction score.
        """
        context = await self.build_debate_context(db, thesis_id)
        llm = LLMProviderFactory.get_provider(model_provider, model_name)

        # ----------------------------------------------------------------------
        # MULTI-AGENT ISOLATION ENFORCEMENT:
        # Bull and Bear receive identical context independently.
        # Neither agent sees the other's outputs.
        # ----------------------------------------------------------------------
        bull_case: BullCase = await llm.generate_bull_case(context)
        bear_case: BearCase = await llm.generate_bear_case(context)

        # Audit agent outputs
        DebateAuditor.audit_case(bull_case, context, "BullAnalyst")
        DebateAuditor.audit_case(bear_case, context, "BearAnalyst")

        # ----------------------------------------------------------------------
        # JUDICIAL ADJUDICATION:
        # Judge receives context, Bull case, and Bear case.
        # ----------------------------------------------------------------------
        judge_synthesis: JudgeSynthesis = await llm.generate_judge_synthesis(
            context=context,
            bull_case=bull_case,
            bear_case=bear_case,
        )
        DebateAuditor.audit_judge(judge_synthesis, context, bull_case, bear_case)

        # Persist debate record
        debate_record = InvestmentDebate(
            id=uuid.uuid4(),
            thesis_id=context.thesis_id,
            symbol=context.symbol,
            decision_timestamp=context.decision_timestamp,
            evidence_snapshot_hash=context.evidence_snapshot_hash,
            evidence_snapshot=[e.model_dump(mode="json") for e in context.evidence_snapshot],
            bull_output=bull_case.model_dump(mode="json"),
            bear_output=bear_case.model_dump(mode="json"),
            judge_output=judge_synthesis.model_dump(mode="json"),
            final_direction=judge_synthesis.final_direction.value,
            conviction_score=judge_synthesis.conviction_score,
            recommendation_state=judge_synthesis.recommendation_state.value,
            model_provider=llm.provider_name,
            model_name=llm.model_name,
            prompt_version="v1.0",
            token_cost_metadata={"tokens": 0, "cost_usd": 0.0},
        )

        db.add(debate_record)

        # Update thesis conviction and direction
        thesis_orm = await thesis_service.get_thesis_by_id(db, thesis_id)
        if thesis_orm:
            thesis_orm.conviction_score = judge_synthesis.conviction_score
            thesis_orm.direction = judge_synthesis.final_direction.value

        await db.commit()
        await db.refresh(debate_record)
        return debate_record

    async def get_debate_by_id(
        self,
        db: AsyncSession,
        debate_id: uuid.UUID,
    ) -> Optional[InvestmentDebate]:
        """Retrieves an InvestmentDebate record by its UUID."""
        stmt = select(InvestmentDebate).where(InvestmentDebate.id == debate_id)
        return (await db.execute(stmt)).scalars().first()

    async def get_latest_debate_for_thesis(
        self,
        db: AsyncSession,
        thesis_id: uuid.UUID,
    ) -> Optional[InvestmentDebate]:
        """Retrieves the most recent InvestmentDebate record for a thesis."""
        stmt = (
            select(InvestmentDebate)
            .where(InvestmentDebate.thesis_id == thesis_id)
            .order_by(desc(InvestmentDebate.created_at))
        )
        return (await db.execute(stmt)).scalars().first()


debate_service = DebateService()
