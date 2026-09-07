from __future__ import annotations
import uuid
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.models.base import Base
from app.schemas.market import MarketType
from app.schemas.quant import QuantSignal, SignalBatch, SignalDirection, SignalCategory
from app.schemas.evidence import (
    ResearchEvidenceCreate,
    EvidenceType,
    EvidencePolarity,
    EvidenceFilterParams,
    ThesisEvidenceDraft,
    compute_evidence_content_hash,
)
from app.engines.research.evidence_service import ResearchEvidenceService, evidence_service
from app.engines.research.quant_bridge import (
    quant_signal_to_evidence,
    signal_batch_to_evidence_list,
    map_signal_direction_to_polarity,
)


@pytest.fixture
async def direct_db_session():
    """Provides a fresh isolated in-memory SQLite session for direct service testing."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    await engine.dispose()


# ------------------------------------------------------------------------------
# 1. Canonical Schema & Timestamp Integrity Tests
# ------------------------------------------------------------------------------

def test_event_and_ingestion_timestamp_separation():
    """Verifies that event_timestamp and ingestion_timestamp remain strictly decoupled."""
    event_time = datetime(2026, 1, 15, 10, 30, tzinfo=timezone.utc)
    ingestion_time = datetime(2026, 1, 15, 10, 35, 12, tzinfo=timezone.utc)

    ev = ResearchEvidenceCreate(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        evidence_type=EvidenceType.QUANT_SIGNAL,
        title="RSI Oversold",
        summary="RSI is 24.5",
        source="OBSEDIAN_QUANT_ENGINE",
        event_timestamp=event_time,
        ingestion_timestamp=ingestion_time,
        provider="QUANT_ENGINE",
        confidence=0.85,
        polarity=EvidencePolarity.SUPPORTING,
        quantitative_value=Decimal("24.50"),
    )

    assert ev.event_timestamp == event_time
    assert ev.ingestion_timestamp == ingestion_time
    assert ev.event_timestamp != ev.ingestion_timestamp
    # Verify temporal causality: event happened before or at ingestion
    assert ev.event_timestamp < ev.ingestion_timestamp


def test_naive_timestamp_strictly_rejected():
    """Verifies that naive (non-timezone aware) timestamps fail schema validation."""
    naive_time = datetime(2026, 1, 15, 10, 30)

    with pytest.raises(ValueError, match="Naive timestamps are strictly forbidden"):
        ResearchEvidenceCreate(
            symbol="BTC/USDT",
            evidence_type=EvidenceType.QUANT_SIGNAL,
            title="Invalid Timestamp",
            summary="Testing naive time rejection",
            source="TEST",
            event_timestamp=naive_time,
            provider="TEST",
        )


def test_deterministic_content_hash_deduplication():
    """Verifies that identical events produce identical SHA-256 fingerprints."""
    ts = datetime(2026, 2, 1, 12, 0, tzinfo=timezone.utc)
    
    hash1 = compute_evidence_content_hash(
        symbol="BTC/USDT",
        evidence_type="QUANT_SIGNAL",
        source="OBSEDIAN_QUANT_ENGINE",
        event_timestamp=ts,
        title="MACD Bullish Cross",
        quantitative_value=Decimal("125.40"),
    )

    hash2 = compute_evidence_content_hash(
        symbol="btc/usdt",  # case insensitive symbol
        evidence_type="quant_signal",
        source="obsedian_quant_engine",
        event_timestamp=ts,
        title="MACD Bullish Cross",
        quantitative_value=125.4,
    )

    assert hash1 == hash2
    assert len(hash1) == 64


# ------------------------------------------------------------------------------
# 2. Database Persistence & Deduplication Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_database_persistence_and_provenance_roundtrip(direct_db_session: AsyncSession):
    """Verifies storing evidence and retrieving it preserves full provenance and UTC datetimes."""
    event_time = datetime(2026, 2, 10, 8, 0, tzinfo=timezone.utc)
    ingest_time = datetime(2026, 2, 10, 8, 1, 30, tzinfo=timezone.utc)

    item = ResearchEvidenceCreate(
        symbol="ETH/USDT",
        market_type=MarketType.CRYPTO,
        entity_id="ethereum",
        evidence_type=EvidenceType.QUANT_SIGNAL,
        title="RSI Oversold Bounce",
        summary="RSI reached 28.4 indicating oversold pressure.",
        source="OBSEDIAN_QUANT_ENGINE",
        source_reference="factor:rsi_14",
        event_timestamp=event_time,
        ingestion_timestamp=ingest_time,
        provider="QUANT_ENGINE",
        confidence=0.90,
        polarity=EvidencePolarity.SUPPORTING,
        quantitative_value=Decimal("28.400000"),
        quantitative_unit="MOMENTUM",
        metadata={"period": 14, "oversold_threshold": 30.0},
    )

    svc = ResearchEvidenceService()
    record, was_created = await svc.store_evidence(direct_db_session, item)

    assert was_created is True
    assert record.id is not None
    assert record.symbol == "ETH/USDT"
    assert record.polarity == "SUPPORTING"
    assert record.quantitative_value == Decimal("28.400000")
    assert record.evidence_metadata["period"] == 14

    # Read back by ID
    fetched = await svc.get_evidence_by_id(direct_db_session, record.id)
    assert fetched is not None
    assert fetched.content_hash == record.content_hash
    assert fetched.event_timestamp.tzinfo is not None
    assert fetched.event_timestamp == event_time
    assert fetched.ingestion_timestamp == ingest_time


@pytest.mark.asyncio
async def test_deduplication_prevents_uncontrolled_copies(direct_db_session: AsyncSession):
    """Verifies that storing duplicate evidence returns existing record without creating duplicate rows."""
    event_time = datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc)

    item = ResearchEvidenceCreate(
        symbol="BTC/USDT",
        evidence_type=EvidenceType.MARKET_DATA,
        title="24h High Volume Outlier",
        summary="Trading volume exceeded 200% of rolling 30-day baseline.",
        source="BINANCE",
        event_timestamp=event_time,
        provider="BINANCE_REST",
        confidence=1.0,
        polarity=EvidencePolarity.NEUTRAL,
        quantitative_value=Decimal("550000000.00"),
        quantitative_unit="USD",
    )

    svc = ResearchEvidenceService()
    # First storage -> created
    rec1, created1 = await svc.store_evidence(direct_db_session, item)
    assert created1 is True

    # Second storage of identical event -> deduplicated
    rec2, created2 = await svc.store_evidence(direct_db_session, item)
    assert created2 is False
    assert rec1.id == rec2.id
    assert rec1.content_hash == rec2.content_hash

    # Query total records
    all_records = await svc.query_evidence(direct_db_session, EvidenceFilterParams(symbol="BTC/USDT"))
    assert len(all_records) == 1


# ------------------------------------------------------------------------------
# 3. Quant Signal -> Evidence Bridge Tests (M4.1 Integration)
# ------------------------------------------------------------------------------

def test_quant_signal_to_evidence_bridge_fidelity():
    """Verifies that M4.1 QuantSignal is converted into ResearchEvidence with zero semantic distortion."""
    ts = datetime(2026, 3, 5, 0, 0, tzinfo=timezone.utc)
    signal = QuantSignal(
        signal_name="rsi_14",
        category=SignalCategory.MOMENTUM,
        symbol="BTC/USDT",
        timestamp=ts,
        value=51.07,
        direction=SignalDirection.NEUTRAL,
        strength=0.0,
        inputs={"period": 14, "oversold": 30.0, "overbought": 70.0},
        explanation="RSI is 51.1, sitting within balanced equilibrium bounds [30.0, 70.0].",
        metadata={"current_rsi": 51.07},
    )

    ev = quant_signal_to_evidence(signal, market_type=MarketType.CRYPTO)

    assert ev.symbol == "BTC/USDT"
    assert ev.market_type == MarketType.CRYPTO
    assert ev.evidence_type == EvidenceType.QUANT_SIGNAL
    assert ev.source == "OBSEDIAN_QUANT_ENGINE"
    assert ev.provider == "QUANT_ENGINE"
    assert ev.event_timestamp == ts
    assert ev.polarity == EvidencePolarity.NEUTRAL
    assert ev.quantitative_value == Decimal("51.070000")
    assert ev.metadata["factor_name"] == "rsi_14"
    assert ev.metadata["inputs"]["period"] == 14
    assert ev.summary == signal.explanation


def test_signal_batch_to_evidence_list():
    """Verifies batch conversion of M4.1 signals including ensemble composite evidence."""
    ts = datetime(2026, 3, 6, 0, 0, tzinfo=timezone.utc)
    signals = [
        QuantSignal(
            signal_name="sma_trend_20_50",
            category=SignalCategory.TREND,
            symbol="BTC/USDT",
            timestamp=ts,
            value=11.84,
            direction=SignalDirection.BULLISH,
            strength=1.0,
            inputs={"fast": 20, "slow": 50},
            explanation="Bullish trend structure.",
        ),
        QuantSignal(
            signal_name="macd",
            category=SignalCategory.TREND,
            symbol="BTC/USDT",
            timestamp=ts,
            value=-251.59,
            direction=SignalDirection.BEARISH,
            strength=0.8,
            inputs={"fast": 12, "slow": 26, "signal": 9},
            explanation="Bearish MACD momentum.",
        ),
    ]

    batch = SignalBatch(
        symbol="BTC/USDT",
        timestamp=ts,
        signals=signals,
        composite_direction=SignalDirection.BULLISH,
        composite_score=0.15,
        summary="Consensus is moderately Bullish.",
    )

    evidence_items = signal_batch_to_evidence_list(batch, market_type=MarketType.CRYPTO, include_composite=True)

    # 2 signals + 1 composite record = 3 records
    assert len(evidence_items) == 3

    # Check signal polarities
    assert evidence_items[0].polarity == EvidencePolarity.SUPPORTING
    assert evidence_items[1].polarity == EvidencePolarity.CONTRADICTING
    assert evidence_items[2].polarity == EvidencePolarity.SUPPORTING
    assert "COMPOSITE_QUANT_SIGNAL" in evidence_items[2].title


# ------------------------------------------------------------------------------
# 4. Multi-Attribute Querying & Temporal Filtering Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_evidence_query_filtering(direct_db_session: AsyncSession):
    """Verifies multi-attribute queries by symbol, type, polarity, and temporal window."""
    svc = ResearchEvidenceService()
    base_time = datetime(2026, 4, 1, 0, 0, tzinfo=timezone.utc)

    # Ingest 3 evidence items across dates and polarities
    items = [
        ResearchEvidenceCreate(
            symbol="BTC/USDT",
            evidence_type=EvidenceType.QUANT_SIGNAL,
            title="BTC Bullish Trend",
            summary="Trend is up",
            source="OBSEDIAN_QUANT_ENGINE",
            event_timestamp=base_time,
            provider="QUANT_ENGINE",
            polarity=EvidencePolarity.SUPPORTING,
        ),
        ResearchEvidenceCreate(
            symbol="BTC/USDT",
            evidence_type=EvidenceType.MACRO,
            title="Interest Rate Cut",
            summary="Macro liquidity easing",
            source="FED",
            event_timestamp=base_time + timedelta(days=2),
            provider="MACRO_FEED",
            polarity=EvidencePolarity.SUPPORTING,
        ),
        ResearchEvidenceCreate(
            symbol="ETH/USDT",
            evidence_type=EvidenceType.NEWS,
            title="Protocol Exploit Report",
            summary="DeFi vulnerability reported",
            source="SECURITY_NEWS",
            event_timestamp=base_time + timedelta(days=3),
            provider="NEWS_FEED",
            polarity=EvidencePolarity.CONTRADICTING,
        ),
    ]

    await svc.store_evidence_batch(direct_db_session, items)

    # Query 1: Filter by symbol
    btc_results = await svc.query_evidence(direct_db_session, EvidenceFilterParams(symbol="BTC/USDT"))
    assert len(btc_results) == 2

    # Query 2: Filter by polarity
    contradicting = await svc.query_evidence(direct_db_session, EvidenceFilterParams(polarity=EvidencePolarity.CONTRADICTING))
    assert len(contradicting) == 1
    assert contradicting[0].symbol == "ETH/USDT"

    # Query 3: Filter by type
    macro_items = await svc.query_evidence(direct_db_session, EvidenceFilterParams(evidence_type=EvidenceType.MACRO))
    assert len(macro_items) == 1
    assert macro_items[0].source == "FED"

    # Query 4: Filter by temporal window
    time_window = await svc.query_evidence(
        direct_db_session,
        EvidenceFilterParams(
            start_time=base_time + timedelta(days=1),
            end_time=base_time + timedelta(days=2, hours=12),
        ),
    )
    assert len(time_window) == 1
    assert time_window[0].title == "Interest Rate Cut"


@pytest.mark.asyncio
async def test_causality_and_no_future_information(direct_db_session: AsyncSession):
    """Verifies that an agent evaluating at time t cannot observe evidence from future events."""
    svc = ResearchEvidenceService()
    decision_t = datetime(2026, 4, 10, 0, 0, tzinfo=timezone.utc)

    past_item = ResearchEvidenceCreate(
        symbol="BTC/USDT",
        evidence_type=EvidenceType.QUANT_SIGNAL,
        title="Past Signal",
        summary="Historical signal at t-1",
        source="OBSEDIAN_QUANT_ENGINE",
        event_timestamp=decision_t - timedelta(days=1),
        provider="QUANT_ENGINE",
    )
    future_item = ResearchEvidenceCreate(
        symbol="BTC/USDT",
        evidence_type=EvidenceType.NEWS,
        title="Future News",
        summary="Event that happens at t+1",
        source="NEWS",
        event_timestamp=decision_t + timedelta(days=1),
        provider="NEWS",
    )

    await svc.store_evidence_batch(direct_db_session, [past_item, future_item])

    # Query at decision_t strictly filters end_time <= decision_t
    available_evidence = await svc.query_evidence(
        direct_db_session,
        EvidenceFilterParams(symbol="BTC/USDT", end_time=decision_t),
    )

    assert len(available_evidence) == 1
    assert available_evidence[0].title == "Past Signal"


# ------------------------------------------------------------------------------
# 5. REST API Integration Tests
# ------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_store_and_get_evidence(async_client: AsyncClient):
    """Tests POST and GET endpoints for single evidence items."""
    ev_time = datetime(2026, 5, 1, 14, 0, tzinfo=timezone.utc).isoformat()
    payload = {
        "symbol": "BTC/USDT",
        "market_type": "CRYPTO",
        "evidence_type": "QUANT_SIGNAL",
        "title": "Bollinger Squeeze",
        "summary": "Bandwidth narrowed to 4.2%",
        "source": "OBSEDIAN_QUANT_ENGINE",
        "event_timestamp": ev_time,
        "provider": "QUANT_ENGINE",
        "confidence": 0.75,
        "polarity": "NEUTRAL",
        "quantitative_value": "4.200000",
        "quantitative_unit": "PERCENT",
        "metadata": {"bandwidth": 4.2},
    }

    res = await async_client.post("/api/v1/research/evidence", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["id"] is not None
    assert data["content_hash"] is not None
    assert data["symbol"] == "BTC/USDT"

    ev_id = data["id"]
    get_res = await async_client.get(f"/api/v1/research/evidence/{ev_id}")
    assert get_res.status_code == 200
    assert get_res.json()["title"] == "Bollinger Squeeze"


@pytest.mark.asyncio
async def test_api_batch_create_and_deduplication(async_client: AsyncClient):
    """Tests POST /batch endpoint with deduplication reporting."""
    ev_time = datetime(2026, 5, 2, 0, 0, tzinfo=timezone.utc).isoformat()
    item = {
        "symbol": "SOL/USDT",
        "evidence_type": "ON_CHAIN",
        "title": "Active Wallet Expansion",
        "summary": "Daily active addresses grew 18%",
        "source": "ON_CHAIN_PROBE",
        "event_timestamp": ev_time,
        "provider": "SOLANA_RPC",
        "confidence": 0.88,
        "polarity": "SUPPORTING",
    }

    batch_payload = {"items": [item, item]}  # Duplicate item in same batch
    res = await async_client.post("/api/v1/research/evidence/batch", json=batch_payload)
    assert res.status_code == 201
    data = res.json()
    assert data["created_count"] == 1
    assert data["deduplicated_count"] == 1


@pytest.mark.asyncio
async def test_api_query_by_instrument(async_client: AsyncClient):
    """Tests GET /api/v1/research/evidence/instrument/{symbol}."""
    res = await async_client.get("/api/v1/research/evidence/instrument/BTC/USDT")
    assert res.status_code == 200
    assert isinstance(res.json(), list)


# ------------------------------------------------------------------------------
# 6. Milestone 4.3 Investment Thesis Preparation Schema Test
# ------------------------------------------------------------------------------

def test_thesis_evidence_draft_structure():
    """Verifies that M4.3 thesis draft schema can cleanly reference categorized evidence IDs."""
    draft = ThesisEvidenceDraft(
        symbol="BTC/USDT",
        market_type=MarketType.CRYPTO,
        title="Q1 2026 BTC Halving Cycle Momentum Thesis",
        summary="Structural supply contraction combined with technical breakout signals.",
        direction="BULLISH",
        target_horizon_days=60,
        supporting_evidence_ids=["id-1", "id-2"],
        contradicting_evidence_ids=["id-3"],
        neutral_evidence_ids=["id-4"],
    )

    assert len(draft.supporting_evidence_ids) == 2
    assert len(draft.contradicting_evidence_ids) == 1
    assert len(draft.neutral_evidence_ids) == 1
    assert draft.direction == "BULLISH"


@pytest.mark.asyncio
async def test_historical_evidence_immutability_and_versioning(direct_db_session: AsyncSession):
    """Verifies that historical evidence is never silently overwritten, but versioned with lineage."""
    svc = ResearchEvidenceService()
    ts = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)

    # Version 1 of earnings announcement
    v1_item = ResearchEvidenceCreate(
        symbol="AAPL",
        evidence_type=EvidenceType.CORPORATE_EVENT,
        title="Q2 Earnings Prelim",
        summary="Preliminary EPS estimate $1.40",
        source="COMPANY_PR",
        event_timestamp=ts,
        provider="EDGAR",
        quantitative_value=Decimal("1.40"),
    )

    rec_v1, _ = await svc.store_evidence(direct_db_session, v1_item)
    assert rec_v1.version == 1
    assert rec_v1.is_superseded is False

    # Version 2 (revised official filing) supersedes Version 1
    v2_item = ResearchEvidenceCreate(
        symbol="AAPL",
        evidence_type=EvidenceType.CORPORATE_EVENT,
        title="Q2 Earnings Final 10-Q",
        summary="Final audited EPS $1.43",
        source="SEC_10Q",
        event_timestamp=ts,
        provider="EDGAR",
        quantitative_value=Decimal("1.43"),
    )

    old_rec, new_rec = await svc.supersede_evidence(direct_db_session, rec_v1.id, v2_item)

    # Verify old record is preserved but marked superseded
    assert old_rec.id == rec_v1.id
    assert old_rec.is_superseded is True
    assert old_rec.superseded_by_id == new_rec.id
    assert old_rec.quantitative_value == Decimal("1.40")

    # Verify new record is version 2 and active
    assert new_rec.version == 2
    assert new_rec.is_superseded is False
    assert new_rec.quantitative_value == Decimal("1.43")

    # Default query excludes superseded records
    active_query = await svc.query_evidence(direct_db_session, EvidenceFilterParams(symbol="AAPL"))
    assert len(active_query) == 1
    assert active_query[0].version == 2

    # Query with include_superseded=True retrieves both historical versions
    history_query = await svc.query_evidence(direct_db_session, EvidenceFilterParams(symbol="AAPL", include_superseded=True))
    assert len(history_query) == 2
