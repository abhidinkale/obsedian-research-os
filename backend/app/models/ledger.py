from __future__ import annotations
from typing import Optional, Dict, Any
from sqlalchemy import String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin


class DecisionLedgerEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Immutable audit trail for all agent deliberations, risk engine rejections,
    and paper trade executions.
    """
    __tablename__ = "decision_ledger"

    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(100), nullable=False, index=True)  # e.g., PORTFOLIO_MANAGER, RISK_ENGINE
    market_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    symbol: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)  # APPROVED, REJECTED, EXECUTED, FAILED
    reasoning: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_payload: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
