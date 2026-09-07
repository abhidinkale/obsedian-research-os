from __future__ import annotations
import uuid
from decimal import Decimal
from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy import String, Numeric, DateTime, ForeignKey, JSON, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin, UTCDateTime


class BacktestRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Persistent audit and reproducibility record for backtest runs.
    Captures complete strategy parameters, friction configuration,
    data provenance, and quantitative results.
    """
    __tablename__ = "backtest_runs"

    strategy_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    strategy_params: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    symbols: Mapped[List[str]] = mapped_column(JSON, nullable=False)
    market_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    start_date: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    end_date: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    initial_capital: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    ending_capital: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    total_return_pct: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    fee_bps: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    slippage_bps: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(30), nullable=False)
    data_provenance: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    metrics: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    benchmark_metrics: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="COMPLETED", nullable=False)

    # Relationships
    trades: Mapped[List[BacktestTradeRecord]] = relationship(
        "BacktestTradeRecord", back_populates="backtest_run", cascade="all, delete-orphan"
    )


class BacktestTradeRecord(Base, UUIDPrimaryKeyMixin):
    """
    Granular trade fill record within a persistent backtest run.
    """
    __tablename__ = "backtest_trades"
    __table_args__ = (
        Index("ix_backtest_trade_lookup", "backtest_id", "symbol", "timestamp"),
    )

    backtest_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("backtest_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    trade_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    order_id: Mapped[str] = mapped_column(String(50), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    side: Mapped[str] = mapped_column(String(10), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    slippage: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, index=True)
    realized_pnl: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)

    backtest_run: Mapped[BacktestRecord] = relationship("BacktestRecord", back_populates="trades")
