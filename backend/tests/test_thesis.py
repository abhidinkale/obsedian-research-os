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
    InvestmentThesisSynthesizeRequest,
    InvestmentThesisUpdateStatusRequest,
    ThesisStatus,
    ThesisDirection,
    EvidenceRole,
    ThesisArgumentCreate,
    ThesisEvidenceItemCreate,
)
from app.engines.research.evidence_service import ResearchEvidenceService
from app.engines.thesis.service import InvestmentThesisService, thesis_service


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


# ------------------------------------------------------------------------------
# 1. Conviction Score Mathematical Calculation Tests
# ------------------------------------------------------------------------------

def test_conviction_score_math():
    """Verifies mathematical conviction scoring across various Bull/Bear weights."""
    svc = InvestmentThesisService()

    # Equilibrium (no evidence) -> 0.50
    assert svc.calculate_conviction([]) == 0.50

    # Pure Bull (1 supporting weight 1.0 conf 1.0) -> 1.00
    assert svc.calculate_conviction([(EvidenceRole.SUPPORTING, 1.0, 1.0)]) == 1.00

    # Pure Bear (1 contradicting weight 1.0 conf 1.0) -> 0.00
    assert svc.calculate_conviction([(EvidenceRole.CONTRADICTING, 1.0, 1.0)]) == 0.00

    # 50/50 Balanced -> 0.50
    assert svc.calculate_conviction([
        (EvidenceRole.SUPPORTING, 1.0, 1.0),
        (EvidenceRole.CONTRADICTING, 1.0, 1.0),
    ]) == 0.50

    # 3 Supporting vs 1 Contradicting -> 3 / 4 = 0.75
    assert svc.calculate_conviction([
        (EvidenceRole.SUPPORTING, 1.0, 1.0),
        (EvidenceRole.SUPPORTING, 1.0, 1.0),
        (EvidenceRole.SUPPORTING, 1.0, 1.0),
        (EvidenceRole.CONTRADICTING, 1.0, 1.0),
    ]) == 0.75

    # Weighted confidence: Supporting (w=2.0, conf=0.8) vs Contradicting (w=1.0, conf=0.4)
    # S = 1.6, C = 0.4 => 1.6 / 2.0 = 0.80
    assert svc.calculate_conviction([
        (EvidenceRole.SUPPORTING, 2.0, 0.8),
        (EvidenceRole.CONTRADICTING, 1.0, 0.4),
    ]) == 0.80


# ------------------------------------------------------------------------------
# 2. Thesis Creation & Relational Evidence Linkage Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_thesis_creation_with_valid_evidence_links(direct_db_session: AsyncSession):
    """Verifies creating a thesis with explicitly linked supporting & contradicting evidence."""
    ev_svc = ResearchEvidenceService()
    th_svc = InvestmentThesisService()
    base_t = datetime(2026, 7, 1, 0, 0, tzinfo=timezone.utc)

    # 1. Seed two research evidence records in database
    ev1, _ = await ev_svc.store_evidence(
        direct_db_session,
        ResearchEvidenceCreate(
            symbol="BTC/USDT",
            evidence_type=EvidenceType.QUANT_SIGNAL,
            title="SMA Trend Bullish",
            summary="Fast SMA crossed slow SMA",
            source="OBSEDIAN_QUANT_ENGINE",
            event_timestamp=base_t,
            provider="QUANT_ENGINE",
            confidence=0.90,
            polarity=EvidencePolarity.SUPPORTING,
        ),
    )
    ev2, _ = await ev_svc.store_evidence(
        direct_db_session,
        ResearchEvidenceCreate(
            symbol="BTC/USDT",
            evidence_type=EvidenceType.QUANT_SIGNAL,
            title="MACD Bearish Divergence",
            summary="Histogram contracted",
            source="OBSEDIAN_QUANT_ENGINE",
            event_timestamp=base_t,
            provider="QUANT_ENGINE",
            confidence=0.70,
            polarity=EvidencePolarity.CONTRADICTING,
        ),
    )

    # 2. Build InvestmentThesisCreate
    req = InvestmentThesisCreate(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        title="BTC Q3 Momentum Thesis",
        direction=ThesisDirection.BULLISH,
        target_horizon_days=60,
        summary="Technical breakout supported by SMA trend despite short-term MACD fatigue.",
        falsification_criteria="Loss of 20-day moving average.",
        arguments=[
            ThesisArgumentCreate(
                agent_source="BULL_AGENT",
                stance="BULL",
                content="Trend alignment remains strongly positive.",
                confidence_score=0.85,
            ),
            ThesisArgumentCreate(
                agent_source="BEAR_AGENT",
                stance="BEAR",
                content="MACD histogram divergence threatens short-term pullback.",
                confidence_score=0.60,
            ),
        ],
        evidence_links=[
            ThesisEvidenceItemCreate(evidence_id=ev1.id, role=EvidenceRole.SUPPORTING, weight=1.0),
            ThesisEvidenceItemCreate(evidence_id=ev2.id, role=EvidenceRole.CONTRADICTING, weight=1.0),
        ],
    )

    created = await th_svc.create_thesis(direct_db_session, req)

    assert created is not None
    assert created.id is not None
    assert created.symbol == "BTC/USDT"
    assert created.status == "ACTIVE"
    assert len(created.arguments) == 2
    assert len(created.evidence_links) == 2

    # S = 0.90, C = 0.70 => 0.90 / 1.60 = 0.5625
    assert created.conviction_score == 0.5625

    # Verify response conversion schema
    read_schema = th_svc.to_read_schema(created)
    assert read_schema.supporting_evidence_count == 1
    assert read_schema.contradicting_evidence_count == 1
    assert read_schema.evidence_links[0].evidence_title == "SMA Trend Bullish"


@pytest.mark.asyncio
async def test_thesis_creation_rejects_missing_evidence_id(direct_db_session: AsyncSession):
    """Verifies that referencing non-existent evidence IDs raises an explicit error."""
    th_svc = InvestmentThesisService()
    fake_id = uuid.uuid4()

    req = InvestmentThesisCreate(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        title="Invalid Thesis",
        summary="Should fail",
        evidence_links=[
            ThesisEvidenceItemCreate(evidence_id=fake_id, role=EvidenceRole.SUPPORTING),
        ],
    )

    with pytest.raises(ValueError, match="Referenced research evidence not found"):
        await th_svc.create_thesis(direct_db_session, req)


@pytest.mark.asyncio
async def test_thesis_creation_rejects_future_evidence_lookahead(direct_db_session: AsyncSession):
    """Verifies strict prevention of look-ahead bias: future evidence cannot be attached."""
    ev_svc = ResearchEvidenceService()
    th_svc = InvestmentThesisService()

    # Create evidence with future event timestamp
    future_time = datetime.now(timezone.utc) + timedelta(days=5)
    future_ev, _ = await ev_svc.store_evidence(
        direct_db_session,
        ResearchEvidenceCreate(
            symbol="BTC/USDT",
            evidence_type=EvidenceType.NEWS,
            title="Future Event Announcement",
            summary="Event in future",
            source="LEAK_DETECTOR",
            event_timestamp=future_time,
            provider="TEST",
        ),
    )

    req = InvestmentThesisCreate(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        title="Look-Ahead Bias Test Thesis",
        summary="Should be rejected",
        evidence_links=[
            ThesisEvidenceItemCreate(evidence_id=future_ev.id, role=EvidenceRole.SUPPORTING),
        ],
    )

    with pytest.raises(ValueError, match="Look-ahead bias violation"):
        await th_svc.create_thesis(direct_db_session, req)


# ------------------------------------------------------------------------------
# 3. Deterministic Thesis Synthesis Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_thesis_synthesis_from_evidence(direct_db_session: AsyncSession):
    """Verifies deterministic synthesis of an investment thesis from active research evidence."""
    ev_svc = ResearchEvidenceService()
    th_svc = InvestmentThesisService()
    base_t = datetime(2026, 7, 5, 0, 0, tzinfo=timezone.utc)

    # Ingest 3 supporting, 1 contradicting, 1 neutral evidence items
    ev_items = [
        ResearchEvidenceCreate(
            symbol="SOL/USDT",
            evidence_type=EvidenceType.QUANT_SIGNAL,
            title="RSI Bullish Momentum",
            summary="RSI above 60 with upward slope",
            source="OBSEDIAN_QUANT_ENGINE",
            event_timestamp=base_t,
            provider="QUANT_ENGINE",
            polarity=EvidencePolarity.SUPPORTING,
            confidence=0.80,
        ),
        ResearchEvidenceCreate(
            symbol="SOL/USDT",
            evidence_type=EvidenceType.QUANT_SIGNAL,
            title="SMA 20/50 Golden Alignment",
            summary="Price above fast and slow SMAs",
            source="OBSEDIAN_QUANT_ENGINE",
            event_timestamp=base_t,
            provider="QUANT_ENGINE",
            polarity=EvidencePolarity.SUPPORTING,
            confidence=0.90,
        ),
        ResearchEvidenceCreate(
            symbol="SOL/USDT",
            evidence_type=EvidenceType.ON_CHAIN,
            title="Active Addresses Expansion",
            summary="18% weekly growth in active wallets",
            source="SOLANA_RPC",
            event_timestamp=base_t,
            provider="ON_CHAIN_INDEXER",
            polarity=EvidencePolarity.SUPPORTING,
            confidence=0.85,
        ),
        ResearchEvidenceCreate(
            symbol="SOL/USDT",
            evidence_type=EvidenceType.QUANT_SIGNAL,
            title="Bollinger Band High Extension",
            summary="Price touching upper band",
            source="OBSEDIAN_QUANT_ENGINE",
            event_timestamp=base_t,
            provider="QUANT_ENGINE",
            polarity=EvidencePolarity.CONTRADICTING,
            confidence=0.70,
        ),
        ResearchEvidenceCreate(
            symbol="SOL/USDT",
            evidence_type=EvidenceType.MACRO,
            title="Macro Range Consolidation",
            summary="Broad market trading sideways",
            source="MACRO_FEED",
            event_timestamp=base_t,
            provider="MACRO_INDEX",
            polarity=EvidencePolarity.NEUTRAL,
            confidence=0.50,
        ),
    ]

    await ev_svc.store_evidence_batch(direct_db_session, ev_items)

    # Synthesize thesis
    synth_req = InvestmentThesisSynthesizeRequest(
        symbol="SOL/USDT",
        market_type=MarketType.CRYPTO,
        target_horizon_days=90,
    )

    thesis = await th_svc.synthesize_thesis_from_evidence(direct_db_session, synth_req)

    assert thesis is not None
    assert thesis.symbol == "SOL/USDT"
    assert thesis.direction == "BULLISH"
    assert thesis.conviction_score > 0.60
    assert len(thesis.arguments) == 3  # Bull, Bear, Neutral
    assert len(thesis.evidence_links) == 5
    assert thesis.falsification_criteria is not None


# ------------------------------------------------------------------------------
# 4. Lifecycle State Machine Transitions & Audit Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_thesis_lifecycle_state_transitions(direct_db_session: AsyncSession):
    """Verifies state transitions from ACTIVE to INVALIDATED (with audit timestamp & reason)."""
    th_svc = InvestmentThesisService()

    # Create active thesis
    req = InvestmentThesisCreate(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        title="Lifecycle Test Thesis",
        summary="Testing state transitions",
    )
    thesis = await th_svc.create_thesis(direct_db_session, req)
    assert thesis.status == "ACTIVE"
    assert thesis.invalidated_at is None

    # Invalidate thesis
    reason_str = "Price breached stop-loss threshold at $58,000; bear case confirmed."
    invalidated = await th_svc.update_thesis_status(
        direct_db_session,
        thesis_id=thesis.id,
        new_status=ThesisStatus.INVALIDATED,
        reason=reason_str,
    )

    assert invalidated.status == "INVALIDATED"
    assert invalidated.invalidation_reason == reason_str
    assert invalidated.invalidated_at is not None

    # Close thesis
    closed = await th_svc.update_thesis_status(
        direct_db_session,
        thesis_id=thesis.id,
        new_status=ThesisStatus.CLOSED,
        reason="Investment horizon completed successfully.",
    )
    assert closed.status == "CLOSED"


# ------------------------------------------------------------------------------
# 5. REST API Integration Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_create_and_get_thesis(async_client: AsyncClient):
    """Tests POST /api/v1/theses and GET /api/v1/theses/{id}."""
    payload = {
        "symbol": "ETH/USDT",
        "market_type": "CRYPTO",
        "title": "Ethereum Staking & Layer-2 Thesis",
        "direction": "BULLISH",
        "target_horizon_days": 180,
        "summary": "Scaling roadmap execution combined with deflationary burn mechanics.",
        "falsification_criteria": "L2 transaction activity stalls.",
        "arguments": [
            {
                "agent_source": "BULL_AGENT",
                "stance": "BULL",
                "content": "Gas fee burn reduces circulating supply.",
                "confidence_score": 0.85,
            }
        ],
        "evidence_links": [],
    }

    create_res = await async_client.post("/api/v1/theses", json=payload)
    assert create_res.status_code == 201
    created_data = create_res.json()
    assert created_data["id"] is not None
    assert created_data["symbol"] == "ETH/USDT"
    assert created_data["conviction_score"] == 0.5

    t_id = created_data["id"]
    get_res = await async_client.get(f"/api/v1/theses/{t_id}")
    assert get_res.status_code == 200
    assert get_res.json()["title"] == "Ethereum Staking & Layer-2 Thesis"


@pytest.mark.asyncio
async def test_api_synthesize_thesis(async_client: AsyncClient):
    """Tests POST /api/v1/theses/synthesize endpoint."""
    # First seed a research evidence record via API
    ev_payload = {
        "symbol": "AVAX/USDT",
        "market_type": "CRYPTO",
        "evidence_type": "QUANT_SIGNAL",
        "title": "AVAX Momentum Surge",
        "summary": "Strong volume breakout",
        "source": "OBSEDIAN_QUANT_ENGINE",
        "event_timestamp": datetime.now(timezone.utc).isoformat(),
        "provider": "QUANT_ENGINE",
        "polarity": "SUPPORTING",
        "confidence": 0.90,
    }
    ev_res = await async_client.post("/api/v1/research/evidence", json=ev_payload)
    assert ev_res.status_code == 201

    # Synthesize thesis
    synth_payload = {
        "symbol": "AVAX/USDT",
        "market_type": "CRYPTO",
        "target_horizon_days": 90,
    }
    synth_res = await async_client.post("/api/v1/theses/synthesize", json=synth_payload)
    assert synth_res.status_code == 201
    data = synth_res.json()
    assert data["symbol"] == "AVAX/USDT"
    assert data["direction"] == "BULLISH"
    assert data["supporting_evidence_count"] >= 1


@pytest.mark.asyncio
async def test_api_update_thesis_status(async_client: AsyncClient):
    """Tests PATCH /api/v1/theses/{id}/status endpoint."""
    create_payload = {
        "symbol": "MATIC/USDT",
        "market_type": "CRYPTO",
        "title": "Status Update Test",
        "summary": "Test",
    }
    res = await async_client.post("/api/v1/theses", json=create_payload)
    t_id = res.json()["id"]

    patch_payload = {
        "status": "INVALIDATED",
        "reason": "Market structure invalidated on breakdown.",
    }
    patch_res = await async_client.patch(f"/api/v1/theses/{t_id}/status", json=patch_payload)
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "INVALIDATED"
    assert patch_res.json()["invalidation_reason"] == "Market structure invalidated on breakdown."
