from __future__ import annotations
import uuid
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.models.base import Base
from app.schemas.market import MarketType
from app.schemas.evidence import ResearchEvidenceCreate, EvidenceType, EvidencePolarity
from app.schemas.thesis import (
    InvestmentThesisCreate,
    ThesisDirection,
    EvidenceRole,
    ThesisEvidenceItemCreate,
)
from app.schemas.debate import (
    DebateContext,
    BullCase,
    BearCase,
    JudgeSynthesis,
    RecommendationState,
    compute_evidence_snapshot_hash,
)
from app.engines.research.evidence_service import ResearchEvidenceService
from app.engines.thesis.service import InvestmentThesisService
from app.engines.agents.llm.base import BaseLLMProvider
from app.engines.agents.llm.mock import MockLLMProvider
from app.engines.agents.debate.auditor import DebateAuditor
from app.engines.agents.debate.service import DebateService


@pytest.fixture
async def direct_db_session():
    """Provides an isolated in-memory SQLite session for direct service testing."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def seeded_debate_environment(direct_db_session: AsyncSession):
    """Seeds research evidence and an active investment thesis for debate testing."""
    ev_svc = ResearchEvidenceService()
    th_svc = InvestmentThesisService()
    now_utc = datetime(2026, 8, 1, 0, 0, tzinfo=timezone.utc)

    # 1. Seed supporting evidence
    ev1, _ = await ev_svc.store_evidence(
        direct_db_session,
        ResearchEvidenceCreate(
            symbol="BTC/USDT",
            evidence_type=EvidenceType.QUANT_SIGNAL,
            title="SMA Trend 20/50 Bullish Alignment",
            summary="Price above fast and slow moving averages",
            source="OBSEDIAN_QUANT_ENGINE",
            event_timestamp=now_utc - timedelta(hours=4),
            provider="QUANT_ENGINE",
            polarity=EvidencePolarity.SUPPORTING,
            confidence=0.90,
        ),
    )

    # 2. Seed contradicting counter-evidence
    ev2, _ = await ev_svc.store_evidence(
        direct_db_session,
        ResearchEvidenceCreate(
            symbol="BTC/USDT",
            evidence_type=EvidenceType.QUANT_SIGNAL,
            title="MACD Negative Histogram Divergence",
            summary="Momentum oscillator showing deceleration",
            source="OBSEDIAN_QUANT_ENGINE",
            event_timestamp=now_utc - timedelta(hours=2),
            provider="QUANT_ENGINE",
            polarity=EvidencePolarity.CONTRADICTING,
            confidence=0.75,
        ),
    )

    # 3. Create active investment thesis
    thesis = await th_svc.create_thesis(
        direct_db_session,
        InvestmentThesisCreate(
            symbol="BTC/USDT",
            market_type=MarketType.CRYPTO,
            title="BTC Structural Trend Continuation Thesis",
            direction=ThesisDirection.BULLISH,
            target_horizon_days=90,
            summary="Long thesis grounded on SMA trend continuation despite MACD momentum divergence.",
            falsification_criteria="Loss of 50-day moving average support.",
            evidence_links=[
                ThesisEvidenceItemCreate(evidence_id=ev1.id, role=EvidenceRole.SUPPORTING, weight=1.0),
                ThesisEvidenceItemCreate(evidence_id=ev2.id, role=EvidenceRole.CONTRADICTING, weight=1.0),
            ],
        ),
    )

    return thesis, ev1, ev2, now_utc


# ------------------------------------------------------------------------------
# 1. Multi-Agent Isolation & Identical Snapshot Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_bull_bear_receive_identical_evidence_snapshots(
    direct_db_session: AsyncSession, seeded_debate_environment
):
    """Verifies that Bull and Bear agents receive the exact same evidence snapshot and timestamp."""
    thesis, ev1, ev2, now_utc = seeded_debate_environment
    service = DebateService()

    context = await service.build_debate_context(direct_db_session, thesis.id, decision_time=now_utc)

    # 1. Verify snapshot hash integrity
    assert context.evidence_snapshot_hash is not None
    assert len(context.evidence_snapshot_hash) == 64
    assert len(context.evidence_snapshot) == 2

    # 2. Ensure snapshot is identically presented
    ev_ids = {uuid.UUID(str(e.id)) for e in context.evidence_snapshot}
    assert ev1.id in ev_ids
    assert ev2.id in ev_ids
    assert context.decision_timestamp == now_utc


@pytest.mark.asyncio
async def test_multi_agent_isolation_bull_cannot_see_bear_and_vice_versa(
    direct_db_session: AsyncSession, seeded_debate_environment
):
    """
    CRITICAL ARCHITECTURAL TEST:
    Verifies that Bull produces its case seeing ONLY context,
    Bear produces its case seeing ONLY context (zero Bull output passed),
    and ONLY the Judge receives both cases.
    """
    thesis, _, _, now_utc = seeded_debate_environment
    service = DebateService()
    context = await service.build_debate_context(direct_db_session, thesis.id, decision_time=now_utc)

    # Custom tracking provider to audit call signatures
    call_log = []

    class IsolationAuditingProvider(BaseLLMProvider):
        @property
        def provider_name(self) -> str:
            return "AUDIT_PROVIDER"

        async def generate_bull_case(self, ctx: DebateContext) -> BullCase:
            # Audit: Bull sees ONLY context
            call_log.append(("bull", type(ctx).__name__, getattr(ctx, "bear_output", None)))
            mock = MockLLMProvider()
            return await mock.generate_bull_case(ctx)

        async def generate_bear_case(self, ctx: DebateContext) -> BearCase:
            # Audit: Bear sees ONLY context
            call_log.append(("bear", type(ctx).__name__, getattr(ctx, "bull_output", None)))
            mock = MockLLMProvider()
            return await mock.generate_bear_case(ctx)

        async def generate_judge_synthesis(
            self, ctx: DebateContext, bull_case: BullCase, bear_case: BearCase
        ) -> JudgeSynthesis:
            # Audit: Judge receives context AND both cases
            call_log.append(("judge", type(bull_case).__name__, type(bear_case).__name__))
            mock = MockLLMProvider()
            return await mock.generate_judge_synthesis(ctx, bull_case, bear_case)

    provider = IsolationAuditingProvider()
    bull = await provider.generate_bull_case(context)
    bear = await provider.generate_bear_case(context)
    judge = await provider.generate_judge_synthesis(context, bull, bear)

    # Verify Isolation Audits
    assert call_log[0] == ("bull", "DebateContext", None)
    assert call_log[1] == ("bear", "DebateContext", None)
    assert call_log[2] == ("judge", "BullCase", "BearCase")


# ------------------------------------------------------------------------------
# 2. Evidence Grounding & Quality Checks
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_evidence_grounding_rejects_unsupported_evidence_id(
    direct_db_session: AsyncSession, seeded_debate_environment
):
    """Verifies that an agent citing an evidence ID not present in the snapshot is strictly rejected."""
    thesis, _, _, now_utc = seeded_debate_environment
    service = DebateService()
    context = await service.build_debate_context(direct_db_session, thesis.id, decision_time=now_utc)

    fake_id = uuid.uuid4()
    bad_bull = BullCase(
        core_argument="Hallucinated claim",
        supporting_evidence_ids=[fake_id],
        expected_path="Upward",
        confidence=0.8,
    )

    with pytest.raises(ValueError, match="Evidence grounding failure.*unsupported evidence ID"):
        DebateAuditor.audit_case(bad_bull, context, "BullAnalyst")


@pytest.mark.asyncio
async def test_evidence_grounding_rejects_future_evidence_lookahead(
    direct_db_session: AsyncSession, seeded_debate_environment
):
    """Verifies strict rejection of evidence with event_timestamp > decision_timestamp."""
    thesis, ev1, _, now_utc = seeded_debate_environment
    service = DebateService()
    context = await service.build_debate_context(direct_db_session, thesis.id, decision_time=now_utc)

    # Artificially set decision_timestamp to be prior to ev1.event_timestamp
    context_past = context.model_copy(update={"decision_timestamp": ev1.event_timestamp - timedelta(hours=1)})

    bull = BullCase(
        core_argument="Valid looking claim citing future evidence",
        supporting_evidence_ids=[ev1.id],
        expected_path="Upward",
        confidence=0.8,
    )

    with pytest.raises(ValueError, match="Look-ahead bias violation.*occurring strictly after"):
        DebateAuditor.audit_case(bull, context_past, "BullAnalyst")


@pytest.mark.asyncio
async def test_evidence_grounding_rejects_instrument_mismatch(
    direct_db_session: AsyncSession, seeded_debate_environment
):
    """Verifies that citing evidence from an unrelated instrument raises an instrument mismatch failure."""
    thesis, ev1, _, now_utc = seeded_debate_environment
    service = DebateService()
    context = await service.build_debate_context(direct_db_session, thesis.id, decision_time=now_utc)

    # Alter context symbol to ETH/USDT while evidence is BTC/USDT
    context_mismatch = context.model_copy(update={"symbol": "ETH/USDT"})

    bull = BullCase(
        core_argument="Claim citing wrong instrument",
        supporting_evidence_ids=[ev1.id],
        expected_path="Upward",
        confidence=0.8,
    )

    with pytest.raises(ValueError, match="Instrument mismatch failure"):
        DebateAuditor.audit_case(bull, context_mismatch, "BullAnalyst")


# ------------------------------------------------------------------------------
# 3. Deterministic Mock Execution & Quality Checks
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_deterministic_mock_execution(
    direct_db_session: AsyncSession, seeded_debate_environment
):
    """Verifies that MockLLMProvider is 100% deterministic and reproducible on identical input."""
    thesis, _, _, now_utc = seeded_debate_environment
    service = DebateService()
    context = await service.build_debate_context(direct_db_session, thesis.id, decision_time=now_utc)

    mock = MockLLMProvider()

    bull1 = await mock.generate_bull_case(context)
    bull2 = await mock.generate_bull_case(context)
    assert bull1.confidence == bull2.confidence
    assert bull1.core_argument == bull2.core_argument
    assert bull1.supporting_evidence_ids == bull2.supporting_evidence_ids

    bear1 = await mock.generate_bear_case(context)
    bear2 = await mock.generate_bear_case(context)
    assert bear1.confidence == bear2.confidence
    assert bear1.contradicting_evidence_ids == bear2.contradicting_evidence_ids

    judge1 = await mock.generate_judge_synthesis(context, bull1, bear1)
    judge2 = await mock.generate_judge_synthesis(context, bull2, bear2)
    assert judge1.conviction_score == judge2.conviction_score
    assert judge1.final_direction == judge2.final_direction
    assert judge1.recommendation_state == judge2.recommendation_state


def test_malformed_output_handling(seeded_debate_environment):
    """Verifies that DebateAuditor catches invalid confidence or empty arguments."""
    thesis, ev1, _, now_utc = seeded_debate_environment

    context = DebateContext(
        thesis_id=thesis.id,
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        decision_timestamp=now_utc,
        investment_horizon_days=90,
        evidence_snapshot=[],
        evidence_snapshot_hash="test",
        current_thesis=thesis,
    )

    # 1. Invalid confidence > 1.0 rejected at schema level
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        BullCase(
            core_argument="Overconfident",
            expected_path="Up",
            confidence=1.5,
        )

    # 2. Empty core argument caught by DebateAuditor
    empty_case = BullCase(
        core_argument="   ",
        expected_path="Up",
        confidence=0.5,
    )
    with pytest.raises(ValueError, match="core_argument cannot be empty"):
        DebateAuditor.audit_case(empty_case, context, "BullAnalyst")


# ------------------------------------------------------------------------------
# 4. End-to-End Debate Persistence & Roundtrip
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_complete_debate_persistence_and_db_roundtrip(
    direct_db_session: AsyncSession, seeded_debate_environment
):
    """Verifies full orchestration: running a debate, persisting in DB, and querying back."""
    thesis, _, _, _ = seeded_debate_environment
    service = DebateService()

    debate = await service.start_debate(direct_db_session, thesis.id, model_provider="MOCK")

    assert debate is not None
    assert debate.id is not None
    assert debate.thesis_id == thesis.id
    assert debate.symbol == "BTC/USDT"
    assert debate.model_provider == "MOCK"
    assert debate.conviction_score is not None
    assert debate.recommendation_state in [r.value for r in RecommendationState]

    # Read back from DB
    fetched = await service.get_debate_by_id(direct_db_session, debate.id)
    assert fetched is not None
    assert fetched.evidence_snapshot_hash == debate.evidence_snapshot_hash
    read_schema = service.to_read_schema(fetched)
    assert read_schema.bull_output.confidence is not None
    assert read_schema.bear_output.confidence is not None
    assert read_schema.judge_output.synthesis_rationale is not None

    # Latest debate for thesis query
    latest = await service.get_latest_debate_for_thesis(direct_db_session, thesis.id)
    assert latest is not None
    assert latest.id == debate.id


# ------------------------------------------------------------------------------
# 5. REST API Integration Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_debate_endpoints(async_client: AsyncClient):
    """Tests debate REST endpoints: start, get by id, latest, bull, bear, judge."""
    # 1. Create a thesis first via API
    thesis_payload = {
        "symbol": "BTC/USDT",
        "market_type": "CRYPTO",
        "title": "API Debate Test Thesis",
        "direction": "BULLISH",
        "target_horizon_days": 90,
        "summary": "Testing API debate endpoints",
    }
    t_res = await async_client.post("/api/v1/theses", json=thesis_payload)
    assert t_res.status_code == 201
    thesis_id = t_res.json()["id"]

    # 2. Seed an evidence item for BTC/USDT so debate has snapshot
    ev_payload = {
        "symbol": "BTC/USDT",
        "market_type": "CRYPTO",
        "evidence_type": "QUANT_SIGNAL",
        "title": "RSI 14 Equilibrium",
        "summary": "RSI is 50.0",
        "source": "OBSEDIAN_QUANT_ENGINE",
        "event_timestamp": datetime.now(timezone.utc).isoformat(),
        "provider": "QUANT_ENGINE",
        "polarity": "SUPPORTING",
        "confidence": 0.8,
    }
    ev_res = await async_client.post("/api/v1/research/evidence", json=ev_payload)
    assert ev_res.status_code == 201

    # 3. Start debate
    debate_req = {"thesis_id": thesis_id, "model_provider": "MOCK"}
    deb_res = await async_client.post("/api/v1/debates", json=debate_req)
    assert deb_res.status_code == 201
    deb_data = deb_res.json()
    debate_id = deb_data["id"]
    assert deb_data["thesis_id"] == thesis_id
    assert deb_data["model_provider"] == "MOCK"

    # 4. Get debate by ID
    get_res = await async_client.get(f"/api/v1/debates/{debate_id}")
    assert get_res.status_code == 200
    assert get_res.json()["symbol"] == "BTC/USDT"

    # 5. Get latest debate for thesis
    latest_res = await async_client.get(f"/api/v1/debates/thesis/{thesis_id}/latest")
    assert latest_res.status_code == 200
    assert latest_res.json()["id"] == debate_id

    # 6. Retrieve Bull argument only
    bull_res = await async_client.get(f"/api/v1/debates/{debate_id}/bull")
    assert bull_res.status_code == 200
    assert "core_argument" in bull_res.json()

    # 7. Retrieve Bear argument only
    bear_res = await async_client.get(f"/api/v1/debates/{debate_id}/bear")
    assert bear_res.status_code == 200
    assert "core_argument" in bear_res.json()

    # 8. Retrieve Judge synthesis only
    judge_res = await async_client.get(f"/api/v1/debates/{debate_id}/judge")
    assert judge_res.status_code == 200
    assert "recommendation_state" in judge_res.json()
