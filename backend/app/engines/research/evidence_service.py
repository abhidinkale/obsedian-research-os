from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Tuple
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.evidence import ResearchEvidenceModel
from app.schemas.evidence import (
    ResearchEvidenceCreate,
    ResearchEvidenceResponse,
    EvidenceFilterParams,
    compute_evidence_content_hash,
)
from app.schemas.market import MarketType


class ResearchEvidenceService:
    """
    Core persistence and query service for OBSEDIAN research evidence.
    Enforces deterministic deduplication via SHA-256 fingerprints,
    immutability of historical evidence, and rich multi-dimensional queries.
    """

    @staticmethod
    def to_response_schema(model: ResearchEvidenceModel) -> ResearchEvidenceResponse:
        """Converts an ORM model instance into a validated Pydantic response schema."""
        m_type = MarketType(model.market_type) if model.market_type else None
        return ResearchEvidenceResponse(
            id=str(model.id),
            symbol=model.symbol,
            market_type=m_type,
            entity_id=model.entity_id,
            evidence_type=model.evidence_type,
            title=model.title,
            summary=model.summary,
            source=model.source,
            source_reference=model.source_reference,
            event_timestamp=model.event_timestamp,
            ingestion_timestamp=model.ingestion_timestamp,
            provider=model.provider,
            confidence=model.confidence,
            polarity=model.polarity,
            quantitative_value=model.quantitative_value,
            quantitative_unit=model.quantitative_unit,
            metadata=model.evidence_metadata,
            content_hash=model.content_hash,
            version=model.version,
            is_superseded=model.is_superseded,
            superseded_by_id=str(model.superseded_by_id) if model.superseded_by_id else None,
            created_at=model.created_at,
        )

    async def store_evidence(
        self,
        db: AsyncSession,
        evidence: ResearchEvidenceCreate,
    ) -> Tuple[ResearchEvidenceModel, bool]:
        """
        Stores an evidence record. If an identical record with the same content_hash exists,
        returns the existing record with was_created=False, preventing uncontrolled duplicate copies.
        """
        content_hash = compute_evidence_content_hash(
            symbol=evidence.symbol,
            evidence_type=evidence.evidence_type.value,
            source=evidence.source,
            event_timestamp=evidence.event_timestamp,
            title=evidence.title,
            quantitative_value=evidence.quantitative_value,
        )

        # Check for existing duplicate by content_hash
        stmt = select(ResearchEvidenceModel).where(
            ResearchEvidenceModel.content_hash == content_hash,
            ResearchEvidenceModel.is_superseded.is_(False),
        )
        existing = (await db.execute(stmt)).scalars().first()
        if existing:
            return existing, False

        ingest_ts = evidence.ingestion_timestamp or datetime.now(timezone.utc)
        record = ResearchEvidenceModel(
            id=uuid.uuid4(),
            symbol=evidence.symbol.strip().upper() if evidence.symbol else None,
            market_type=evidence.market_type.value if evidence.market_type else None,
            entity_id=evidence.entity_id,
            evidence_type=evidence.evidence_type.value,
            title=evidence.title.strip(),
            summary=evidence.summary.strip(),
            source=evidence.source.strip().upper(),
            source_reference=evidence.source_reference,
            event_timestamp=evidence.event_timestamp,
            ingestion_timestamp=ingest_ts,
            provider=evidence.provider.strip().upper(),
            confidence=evidence.confidence,
            polarity=evidence.polarity.value,
            quantitative_value=evidence.quantitative_value,
            quantitative_unit=evidence.quantitative_unit,
            evidence_metadata=evidence.metadata or {},
            content_hash=content_hash,
            version=1,
            is_superseded=False,
        )

        db.add(record)
        await db.commit()
        await db.refresh(record)
        return record, True

    async def store_evidence_batch(
        self,
        db: AsyncSession,
        items: List[ResearchEvidenceCreate],
    ) -> Tuple[List[ResearchEvidenceModel], int, int]:
        """
        Atomically stores multiple evidence records, reporting counts for newly created vs deduplicated.
        """
        results: List[ResearchEvidenceModel] = []
        created_count = 0
        dedup_count = 0

        for item in items:
            record, was_created = await self.store_evidence(db, item)
            results.append(record)
            if was_created:
                created_count += 1
            else:
                dedup_count += 1

        return results, created_count, dedup_count

    async def supersede_evidence(
        self,
        db: AsyncSession,
        original_id: uuid.UUID | str,
        new_evidence: ResearchEvidenceCreate,
    ) -> Tuple[ResearchEvidenceModel, ResearchEvidenceModel]:
        """
        Supersedes an existing evidence record with an updated version.
        Guarantees historical evidence cannot be silently overwritten or deleted:
        the previous version is preserved and marked as superseded with a forward pointer.
        """
        orig_uuid = uuid.UUID(str(original_id))
        original = await self.get_evidence_by_id(db, orig_uuid)
        if not original:
            raise ValueError(f"Original evidence '{original_id}' not found for superseding.")

        content_hash = compute_evidence_content_hash(
            symbol=new_evidence.symbol,
            evidence_type=new_evidence.evidence_type.value,
            source=new_evidence.source,
            event_timestamp=new_evidence.event_timestamp,
            title=new_evidence.title,
            quantitative_value=new_evidence.quantitative_value,
        )

        ingest_ts = new_evidence.ingestion_timestamp or datetime.now(timezone.utc)
        new_record = ResearchEvidenceModel(
            id=uuid.uuid4(),
            symbol=new_evidence.symbol.strip().upper() if new_evidence.symbol else None,
            market_type=new_evidence.market_type.value if new_evidence.market_type else None,
            entity_id=new_evidence.entity_id,
            evidence_type=new_evidence.evidence_type.value,
            title=new_evidence.title.strip(),
            summary=new_evidence.summary.strip(),
            source=new_evidence.source.strip().upper(),
            source_reference=new_evidence.source_reference,
            event_timestamp=new_evidence.event_timestamp,
            ingestion_timestamp=ingest_ts,
            provider=new_evidence.provider.strip().upper(),
            confidence=new_evidence.confidence,
            polarity=new_evidence.polarity.value,
            quantitative_value=new_evidence.quantitative_value,
            quantitative_unit=new_evidence.quantitative_unit,
            evidence_metadata=new_evidence.metadata or {},
            content_hash=content_hash,
            version=original.version + 1,
            is_superseded=False,
        )

        db.add(new_record)
        await db.flush()

        original.is_superseded = True
        original.superseded_by_id = new_record.id

        await db.commit()
        await db.refresh(new_record)
        await db.refresh(original)
        return original, new_record

    async def get_evidence_by_id(
        self,
        db: AsyncSession,
        evidence_id: uuid.UUID | str,
    ) -> Optional[ResearchEvidenceModel]:
        """Retrieves a specific evidence record by its primary key ID."""
        target_uuid = uuid.UUID(str(evidence_id))
        stmt = select(ResearchEvidenceModel).where(ResearchEvidenceModel.id == target_uuid)
        return (await db.execute(stmt)).scalars().first()

    async def query_evidence(
        self,
        db: AsyncSession,
        params: EvidenceFilterParams,
    ) -> List[ResearchEvidenceModel]:
        """
        Executes a multi-parameter query over the research evidence corpus.
        Filters by symbol/entity, evidence type, polarity, provider, source,
        and temporal interval based strictly on event_timestamp.
        """
        conditions = []

        if params.symbol:
            conditions.append(ResearchEvidenceModel.symbol == params.symbol.strip().upper())
        if params.entity_id:
            conditions.append(ResearchEvidenceModel.entity_id == params.entity_id.strip())
        if params.evidence_type:
            conditions.append(ResearchEvidenceModel.evidence_type == params.evidence_type.value)
        if params.polarity:
            conditions.append(ResearchEvidenceModel.polarity == params.polarity.value)
        if params.provider:
            conditions.append(ResearchEvidenceModel.provider == params.provider.strip().upper())
        if params.source:
            conditions.append(ResearchEvidenceModel.source == params.source.strip().upper())
        if params.start_time:
            conditions.append(ResearchEvidenceModel.event_timestamp >= params.start_time)
        if params.end_time:
            conditions.append(ResearchEvidenceModel.event_timestamp <= params.end_time)
        if not params.include_superseded:
            conditions.append(ResearchEvidenceModel.is_superseded.is_(False))

        stmt = (
            select(ResearchEvidenceModel)
            .where(and_(*conditions))
            .order_by(ResearchEvidenceModel.event_timestamp.desc(), ResearchEvidenceModel.created_at.desc())
            .offset(params.offset)
            .limit(params.limit)
        )

        return list((await db.execute(stmt)).scalars().all())


evidence_service = ResearchEvidenceService()
