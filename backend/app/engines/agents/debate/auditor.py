from __future__ import annotations
import uuid
from typing import Dict, List, Set, Union
from app.schemas.debate import DebateContext, BullCase, BearCase, JudgeSynthesis
from app.schemas.evidence import ResearchEvidenceResponse


class DebateAuditor:
    """
    Deterministic validation engine enforcing strict evidence grounding,
    zero look-ahead bias, instrument alignment, and output structural integrity
    across Bull, Bear, and Judge agents.
    """

    @staticmethod
    def _build_snapshot_map(context: DebateContext) -> Dict[uuid.UUID, ResearchEvidenceResponse]:
        res: Dict[uuid.UUID, ResearchEvidenceResponse] = {}
        for e in context.evidence_snapshot:
            try:
                res[uuid.UUID(str(e.id))] = e
            except (ValueError, TypeError):
                pass
        return res

    @classmethod
    def audit_case(
        cls,
        case: Union[BullCase, BearCase],
        context: DebateContext,
        agent_role: str,
    ) -> None:
        """
        Audits Bull or Bear case outputs against the immutable DebateContext.
        Raises ValueError immediately if grounding, causality, or structural checks fail.
        """
        # 1. Bounded Confidence Check
        if not (0.0 <= case.confidence <= 1.0):
            raise ValueError(
                f"Quality check failure: {agent_role} confidence ({case.confidence}) outside valid [0.0, 1.0] range."
            )

        # 2. Structural Content Check
        if not case.core_argument or not case.core_argument.strip():
            raise ValueError(f"Quality check failure: {agent_role} core_argument cannot be empty.")

        # 3. Evidence Grounding & Snapshot Presence Checks
        snapshot_map = cls._build_snapshot_map(context)
        cited_ids: List[uuid.UUID] = (
            case.supporting_evidence_ids if isinstance(case, BullCase) else case.contradicting_evidence_ids
        )

        clean_symbol = context.symbol.strip().upper()

        for cid in cited_ids:
            # Check A: Exists in snapshot
            if cid not in snapshot_map:
                raise ValueError(
                    f"Evidence grounding failure: {agent_role} cites unsupported evidence ID '{cid}' "
                    f"not present in the immutable debate snapshot."
                )

            ev = snapshot_map[cid]

            # Check B: Instrument match
            if ev.symbol and ev.symbol.strip().upper() != clean_symbol:
                # Allowed only if entity_id matches or evidence is broad MACRO
                if ev.entity_id != clean_symbol and ev.evidence_type != "MACRO":
                    raise ValueError(
                        f"Instrument mismatch failure: {agent_role} cites evidence '{ev.title}' "
                        f"for symbol '{ev.symbol}', but debate target is '{clean_symbol}'."
                    )

            # Check C: Strict Causality (No Future Information)
            if ev.event_timestamp > context.decision_timestamp:
                raise ValueError(
                    f"Look-ahead bias violation: {agent_role} cites future evidence '{ev.title}' with "
                    f"event_timestamp ({ev.event_timestamp.isoformat()}) occurring strictly after "
                    f"decision_timestamp ({context.decision_timestamp.isoformat()})."
                )

    @classmethod
    def audit_judge(
        cls,
        judge: JudgeSynthesis,
        context: DebateContext,
        bull_case: BullCase,
        bear_case: BearCase,
    ) -> None:
        """
        Audits Judge synthesis against the debate context, Bull case, and Bear case.
        Guarantees the Judge does not fabricate evidence to resolve disagreements.
        """
        # 1. Bounded Conviction Score
        if not (0.0 <= judge.conviction_score <= 1.0):
            raise ValueError(
                f"Quality check failure: Judge conviction_score ({judge.conviction_score}) outside [0.0, 1.0]."
            )

        # 2. Decisive Evidence Grounding
        snapshot_map = cls._build_snapshot_map(context)
        all_cited: Set[uuid.UUID] = set(bull_case.supporting_evidence_ids) | set(bear_case.contradicting_evidence_ids)

        for did in judge.decisive_evidence_ids:
            if did not in snapshot_map:
                raise ValueError(
                    f"Evidence grounding failure: Judge cites decisive evidence ID '{did}' "
                    f"that does not exist in the debate snapshot."
                )

            ev = snapshot_map[did]
            if ev.event_timestamp > context.decision_timestamp:
                raise ValueError(
                    f"Look-ahead bias violation: Judge decisive evidence '{ev.title}' occurs in the future."
                )

        # 3. Non-empty Strongest Arguments
        if not judge.strongest_bull_argument or not judge.strongest_bear_argument:
            raise ValueError("Quality check failure: Judge must identify strongest Bull and Bear arguments.")
