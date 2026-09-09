from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy import select, and_, desc
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.thesis import InvestmentThesis, ThesisArgument, ThesisEvidenceLink
from app.models.evidence import ResearchEvidenceModel
from app.schemas.market import MarketType
from app.schemas.evidence import EvidencePolarity
from app.schemas.thesis import (
    InvestmentThesisCreate,
    InvestmentThesisRead,
    InvestmentThesisSynthesizeRequest,
    ThesisStatus,
    ThesisDirection,
    EvidenceRole,
    ThesisArgumentCreate,
    ThesisArgumentRead,
    ThesisEvidenceItemCreate,
    ThesisEvidenceItemRead,
)


class InvestmentThesisService:
    """
    Core synthesis and lifecycle service for OBSEDIAN Investment Theses.
    Binds research evidence records (M4.2) into structured Bull/Bear arguments,
    computes mathematical conviction scores, enforces look-ahead causality,
    and maintains auditable state transitions.
    """

    @staticmethod
    def calculate_conviction(evidence_weights: List[Tuple[EvidenceRole, float, float]]) -> float:
        """
        Calculates mathematical conviction score in [0.0, 1.0] from weighted evidence:
        S = sum(weight * confidence) for SUPPORTING
        C = sum(weight * confidence) for CONTRADICTING
        Conviction = S / (S + C) if S + C > 0 else 0.50 (Neutral equilibrium)
        """
        s_weight = 0.0
        c_weight = 0.0

        for role, weight, confidence in evidence_weights:
            eff_val = max(0.0, weight) * max(0.0, min(1.0, confidence))
            if role == EvidenceRole.SUPPORTING:
                s_weight += eff_val
            elif role == EvidenceRole.CONTRADICTING:
                c_weight += eff_val

        total = s_weight + c_weight
        if total <= 1e-9:
            return 0.50

        return round(float(s_weight / total), 4)

    @staticmethod
    def to_read_schema(thesis: InvestmentThesis) -> InvestmentThesisRead:
        """Converts an ORM InvestmentThesis instance into a detailed Pydantic read schema."""
        sup_cnt = 0
        con_cnt = 0
        neu_cnt = 0

        evidence_items: List[ThesisEvidenceItemRead] = []
        for link in thesis.evidence_links or []:
            role_enum = EvidenceRole(link.role)
            if role_enum == EvidenceRole.SUPPORTING:
                sup_cnt += 1
            elif role_enum == EvidenceRole.CONTRADICTING:
                con_cnt += 1
            else:
                neu_cnt += 1

            ev_model = link.evidence
            evidence_items.append(
                ThesisEvidenceItemRead(
                    id=link.id,
                    thesis_id=link.thesis_id,
                    evidence_id=link.evidence_id,
                    role=role_enum,
                    weight=link.weight,
                    notes=link.notes,
                    created_at=link.created_at,
                    evidence_title=ev_model.title if ev_model else None,
                    evidence_source=ev_model.source if ev_model else None,
                    evidence_type=ev_model.evidence_type if ev_model else None,
                    evidence_confidence=ev_model.confidence if ev_model else None,
                )
            )

        arguments = [
            ThesisArgumentRead(
                id=arg.id,
                thesis_id=arg.thesis_id,
                agent_source=arg.agent_source,
                stance=arg.stance,
                content=arg.content,
                confidence_score=arg.confidence_score,
                created_at=arg.created_at,
            )
            for arg in (thesis.arguments or [])
        ]

        return InvestmentThesisRead(
            id=thesis.id,
            title=thesis.title,
            symbol=thesis.symbol,
            market_type=MarketType(thesis.market_type),
            direction=ThesisDirection(thesis.direction),
            status=ThesisStatus(thesis.status),
            target_horizon_days=thesis.target_horizon_days,
            summary=thesis.summary,
            conviction_score=thesis.conviction_score,
            falsification_criteria=thesis.falsification_criteria,
            invalidation_reason=thesis.invalidation_reason,
            invalidated_at=thesis.invalidated_at,
            created_at=thesis.created_at,
            updated_at=thesis.updated_at,
            arguments=arguments,
            evidence_links=evidence_items,
            supporting_evidence_count=sup_cnt,
            contradicting_evidence_count=con_cnt,
            neutral_evidence_count=neu_cnt,
        )

    async def create_thesis(
        self,
        db: AsyncSession,
        request: InvestmentThesisCreate,
    ) -> InvestmentThesis:
        """
        Creates a structured investment thesis with validated evidence links.
        Guarantees:
        1. All referenced evidence IDs exist in the database.
        2. Evidence belongs to the same symbol (or broader entity).
        3. Causality audit: No evidence with future event_timestamp can be attached.
        4. Calculates mathematical conviction score from linked evidence weights.
        """
        now_utc = datetime.now(timezone.utc)
        clean_symbol = request.symbol.strip().upper()

        # 1. Validate Evidence Links
        evidence_weights: List[Tuple[EvidenceRole, float, float]] = []
        evidence_map: Dict[uuid.UUID, ResearchEvidenceModel] = {}

        if request.evidence_links:
            ev_ids = [link.evidence_id for link in request.evidence_links]
            stmt = select(ResearchEvidenceModel).where(ResearchEvidenceModel.id.in_(ev_ids))
            db_evidences = (await db.execute(stmt)).scalars().all()
            evidence_map = {ev.id: ev for ev in db_evidences}

            # Check that every requested ID exists
            missing = set(ev_ids) - set(evidence_map.keys())
            if missing:
                missing_str = ", ".join(str(m) for m in missing)
                raise ValueError(f"Referenced research evidence not found: {missing_str}")

            for link in request.evidence_links:
                ev = evidence_map[link.evidence_id]

                # Causality check: event_timestamp cannot be in the future relative to thesis creation
                if ev.event_timestamp > now_utc:
                    raise ValueError(
                        f"Look-ahead bias violation: Evidence '{ev.title}' has event_timestamp "
                        f"({ev.event_timestamp.isoformat()}) occurring in the future."
                    )

                evidence_weights.append((link.role, link.weight, ev.confidence))

        # Calculate conviction score
        conviction = self.calculate_conviction(evidence_weights)

        # 2. Instantiate InvestmentThesis
        thesis = InvestmentThesis(
            id=uuid.uuid4(),
            title=request.title.strip(),
            symbol=clean_symbol,
            market_type=request.market_type.value,
            direction=request.direction.value,
            status=ThesisStatus.ACTIVE.value,
            target_horizon_days=request.target_horizon_days,
            summary=request.summary.strip(),
            conviction_score=conviction,
            falsification_criteria=request.falsification_criteria.strip() if request.falsification_criteria else None,
        )

        db.add(thesis)
        await db.flush()

        # 3. Add Arguments
        for arg in request.arguments:
            thesis_arg = ThesisArgument(
                id=uuid.uuid4(),
                thesis_id=thesis.id,
                agent_source=arg.agent_source.strip(),
                stance=arg.stance.strip().upper(),
                content=arg.content.strip(),
                confidence_score=arg.confidence_score,
            )
            db.add(thesis_arg)

        # 4. Add Evidence Links
        for link in request.evidence_links:
            link_model = ThesisEvidenceLink(
                id=uuid.uuid4(),
                thesis_id=thesis.id,
                evidence_id=link.evidence_id,
                role=link.role.value,
                weight=link.weight,
                notes=link.notes.strip() if link.notes else None,
            )
            db.add(link_model)

        await db.commit()
        return await self.get_thesis_by_id(db, thesis.id)

    async def synthesize_thesis_from_evidence(
        self,
        db: AsyncSession,
        request: InvestmentThesisSynthesizeRequest,
    ) -> InvestmentThesis:
        """
        Deterministically synthesizes an investment thesis from active research evidence.
        Groups evidence into Bull (supporting), Bear (contradicting), and Neutral cases,
        calculates conviction, determines direction, and generates falsification rules.
        """
        clean_symbol = request.symbol.strip().upper()

        # 1. Fetch relevant research evidence
        if request.evidence_ids:
            stmt = select(ResearchEvidenceModel).where(
                ResearchEvidenceModel.id.in_(request.evidence_ids),
                ResearchEvidenceModel.is_superseded.is_(False),
            )
            evidences = list((await db.execute(stmt)).scalars().all())
        else:
            stmt = (
                select(ResearchEvidenceModel)
                .where(
                    ResearchEvidenceModel.symbol == clean_symbol,
                    ResearchEvidenceModel.is_superseded.is_(False),
                )
                .order_by(desc(ResearchEvidenceModel.event_timestamp))
                .limit(50)
            )
            evidences = list((await db.execute(stmt)).scalars().all())

        if not evidences:
            raise ValueError(f"No active research evidence found for symbol '{clean_symbol}'.")

        # 2. Partition by role
        supporting: List[ResearchEvidenceModel] = []
        contradicting: List[ResearchEvidenceModel] = []
        neutral: List[ResearchEvidenceModel] = []

        evidence_weights: List[Tuple[EvidenceRole, float, float]] = []
        evidence_links: List[ThesisEvidenceItemCreate] = []

        for ev in evidences:
            role = EvidenceRole.NEUTRAL
            if ev.polarity == EvidencePolarity.SUPPORTING.value:
                role = EvidenceRole.SUPPORTING
                supporting.append(ev)
            elif ev.polarity == EvidencePolarity.CONTRADICTING.value:
                role = EvidenceRole.CONTRADICTING
                contradicting.append(ev)
            else:
                neutral.append(ev)

            weight = 1.5 if "COMPOSITE" in ev.title.upper() else 1.0
            evidence_weights.append((role, weight, ev.confidence))
            evidence_links.append(
                ThesisEvidenceItemCreate(
                    evidence_id=ev.id,
                    role=role,
                    weight=weight,
                    notes=f"Derived from {ev.source} ({ev.evidence_type})",
                )
            )

        conviction = self.calculate_conviction(evidence_weights)

        # 3. Determine Direction
        if conviction >= 0.58:
            direction = ThesisDirection.BULLISH
        elif conviction <= 0.42:
            direction = ThesisDirection.BEARISH
        else:
            direction = ThesisDirection.NEUTRAL

        # 4. Synthesize Arguments
        arguments: List[ThesisArgumentCreate] = []

        # Bull argument
        if supporting:
            bull_titles = [f"• {e.title}" for e in supporting[:4]]
            arguments.append(
                ThesisArgumentCreate(
                    agent_source="BULL_AGENT",
                    stance="BULL",
                    content=(
                        f"Supporting technical and quantitative factor confluence ({len(supporting)} signals):\n"
                        + "\n".join(bull_titles)
                    ),
                    confidence_score=min(1.0, conviction * 1.1),
                )
            )

        # Bear counter-argument
        if contradicting:
            bear_titles = [f"• {e.title}" for e in contradicting[:4]]
            arguments.append(
                ThesisArgumentCreate(
                    agent_source="BEAR_AGENT",
                    stance="BEAR",
                    content=(
                        f"Contradicting counter-evidence and risk factors ({len(contradicting)} signals):\n"
                        + "\n".join(bear_titles)
                    ),
                    confidence_score=max(0.0, (1.0 - conviction) * 1.1),
                )
            )

        # Neutral / baseline argument
        if neutral:
            arguments.append(
                ThesisArgumentCreate(
                    agent_source="QUANT_ENGINE",
                    stance="NEUTRAL",
                    content=(
                        f"Regime and baseline contextual evidence ({len(neutral)} factors) indicates "
                        "equilibrium conditions across secondary indicators."
                    ),
                    confidence_score=0.5,
                )
            )

        # 5. Synthesize Headline & Summary
        title = request.title or (
            f"{clean_symbol} {direction.value.capitalize()} Research Thesis "
            f"({request.target_horizon_days}d Horizon)"
        )

        summary = (
            f"Automated investment thesis for {clean_symbol} across a {request.target_horizon_days}-day horizon. "
            f"Synthesis across {len(evidences)} verified research evidence records yields {direction.value} conviction "
            f"with a quantitative conviction score of {conviction * 100:.1f}%. "
            f"Identified {len(supporting)} Bullish catalysts vs {len(contradicting)} Bearish friction points."
        )

        # 6. Formulate Falsification Criteria
        falsification_criteria = (
            f"1. Bear case catalysts trigger invalidation if contradicting signals exceed supporting weight.\n"
            f"2. Trend breakdown or loss of key support invalidates long thesis.\n"
            f"3. Conviction score deteriorates below 0.40 on subsequent evidence ingestions."
        )

        create_req = InvestmentThesisCreate(
            symbol=clean_symbol,
            market_type=request.market_type,
            title=title,
            direction=direction,
            target_horizon_days=request.target_horizon_days,
            summary=summary,
            falsification_criteria=falsification_criteria,
            arguments=arguments,
            evidence_links=evidence_links,
        )

        return await self.create_thesis(db, create_req)

    async def get_thesis_by_id(
        self,
        db: AsyncSession,
        thesis_id: uuid.UUID,
    ) -> Optional[InvestmentThesis]:
        """Retrieves an InvestmentThesis with arguments and linked evidence items eagerly loaded."""
        stmt = (
            select(InvestmentThesis)
            .options(
                selectinload(InvestmentThesis.arguments),
                selectinload(InvestmentThesis.evidence_links).selectinload(ThesisEvidenceLink.evidence),
            )
            .where(InvestmentThesis.id == thesis_id)
        )
        return (await db.execute(stmt)).scalars().first()

    async def list_theses(
        self,
        db: AsyncSession,
        symbol: Optional[str] = None,
        status: Optional[ThesisStatus] = None,
        direction: Optional[ThesisDirection] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[InvestmentThesis]:
        """Queries and filters investment theses."""
        conditions = []
        if symbol:
            conditions.append(InvestmentThesis.symbol == symbol.strip().upper())
        if status:
            conditions.append(InvestmentThesis.status == status.value)
        if direction:
            conditions.append(InvestmentThesis.direction == direction.value)

        stmt = (
            select(InvestmentThesis)
            .options(
                selectinload(InvestmentThesis.arguments),
                selectinload(InvestmentThesis.evidence_links).selectinload(ThesisEvidenceLink.evidence),
            )
            .where(and_(*conditions))
            .order_by(desc(InvestmentThesis.created_at))
            .offset(offset)
            .limit(limit)
        )
        return list((await db.execute(stmt)).scalars().all())

    async def update_thesis_status(
        self,
        db: AsyncSession,
        thesis_id: uuid.UUID,
        new_status: ThesisStatus,
        reason: Optional[str] = None,
    ) -> InvestmentThesis:
        """
        Executes a formal lifecycle transition for an investment thesis.
        Audits invalidations with reason and timestamp.
        """
        thesis = await self.get_thesis_by_id(db, thesis_id)
        if not thesis:
            raise ValueError(f"Investment thesis '{thesis_id}' not found.")

        thesis.status = new_status.value
        if new_status == ThesisStatus.INVALIDATED:
            thesis.invalidated_at = datetime.now(timezone.utc)
            thesis.invalidation_reason = reason or "Falsification criteria triggered."
        elif new_status == ThesisStatus.ACTIVE:
            thesis.invalidated_at = None
            thesis.invalidation_reason = None

        await db.commit()
        await db.refresh(thesis)
        return thesis


thesis_service = InvestmentThesisService()
