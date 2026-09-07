"""Initial database schema and Market Data Engine tables

Revision ID: 0001_initial_and_market_data
Revises: 
Create Date: 2026-09-07 14:15:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_and_market_data"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Paper Portfolios & Positions
    op.create_table(
        "paper_portfolios",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(255), nullable=True),
        sa.Column("base_currency", sa.String(10), nullable=False, server_default="USD"),
        sa.Column("initial_cash", sa.Numeric(18, 4), nullable=False),
        sa.Column("cash_balance", sa.Numeric(18, 4), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "paper_positions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("portfolio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("paper_portfolios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("symbol", sa.String(50), nullable=False, index=True),
        sa.Column("market_type", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 8), nullable=False),
        sa.Column("average_entry_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("current_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    # 2. Investment Theses
    op.create_table(
        "investment_theses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("symbol", sa.String(50), nullable=False, index=True),
        sa.Column("market_type", sa.String(20), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("target_horizon_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("falsification_criteria", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "thesis_arguments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("thesis_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("investment_theses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_source", sa.String(50), nullable=False),
        sa.Column("stance", sa.String(10), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    # 3. Decision Ledger
    op.create_table(
        "decision_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("action", sa.String(100), nullable=False, index=True),
        sa.Column("actor", sa.String(100), nullable=False, index=True),
        sa.Column("market_type", sa.String(20), nullable=True),
        sa.Column("symbol", sa.String(50), nullable=True),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("reasoning", sa.Text(), nullable=True),
        sa.Column("metadata_payload", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    # 4. Market Data Engine: Instruments
    op.create_table(
        "market_instruments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("symbol", sa.String(50), nullable=False, index=True),
        sa.Column("market_type", sa.String(20), nullable=False, index=True),
        sa.Column("asset_class", sa.String(20), nullable=False),
        sa.Column("name", sa.String(150), nullable=True),
        sa.Column("base_currency", sa.String(10), nullable=False),
        sa.Column("tick_size", sa.Numeric(18, 6), nullable=False, server_default="0.01"),
        sa.Column("lot_size", sa.Numeric(18, 6), nullable=False, server_default="1.0"),
        sa.Column("is_tradable", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("extra_metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("symbol", "market_type", name="uq_instrument_symbol_market"),
    )

    # 5. Market Data Engine: Historical OHLCV Bars
    op.create_table(
        "market_bars",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("instrument_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("market_instruments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("timeframe", sa.String(10), nullable=False, index=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("open", sa.Numeric(18, 6), nullable=False),
        sa.Column("high", sa.Numeric(18, 6), nullable=False),
        sa.Column("low", sa.Numeric(18, 6), nullable=False),
        sa.Column("close", sa.Numeric(18, 6), nullable=False),
        sa.Column("volume", sa.Numeric(24, 8), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("instrument_id", "timeframe", "timestamp", name="uq_bar_instrument_timeframe_timestamp"),
    )
    op.create_index("ix_bars_lookup", "market_bars", ["instrument_id", "timeframe", "timestamp"])

    # 6. Market Data Engine: Latest Quote Cache Table
    op.create_table(
        "market_quotes_latest",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("instrument_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("market_instruments.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("bid", sa.Numeric(18, 6), nullable=False),
        sa.Column("ask", sa.Numeric(18, 6), nullable=False),
        sa.Column("last_price", sa.Numeric(18, 6), nullable=False),
        sa.Column("volume_24h", sa.Numeric(24, 8), nullable=True),
        sa.Column("high_24h", sa.Numeric(18, 6), nullable=True),
        sa.Column("low_24h", sa.Numeric(18, 6), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("market_quotes_latest")
    op.drop_index("ix_bars_lookup", table_name="market_bars")
    op.drop_table("market_bars")
    op.drop_table("market_instruments")
    op.drop_table("decision_ledger")
    op.drop_table("thesis_arguments")
    op.drop_table("investment_theses")
    op.drop_table("paper_positions")
    op.drop_table("paper_portfolios")
