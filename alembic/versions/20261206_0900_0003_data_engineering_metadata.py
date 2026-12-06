"""data engineering metadata and analytical warehouse schemas

Revision ID: 0003_de_metadata
Revises: 0002_bank_sync_rls
Create Date: 2026-12-06 09:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_de_metadata"
down_revision: str | None = "0002_bank_sync_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS analytics_meta")
    op.execute("CREATE SCHEMA IF NOT EXISTS dw")

    # ── analytics_meta.pipeline_runs ────────────────────────────────────
    op.create_table(
        "pipeline_runs",
        sa.Column("pipeline_run_id", sa.String(length=64), nullable=False),
        sa.Column("batch_id", sa.String(length=64), nullable=False),
        sa.Column("pipeline_name", sa.String(length=128), server_default="FinMind_Transaction_ETL", nullable=False),
        sa.Column("execution_status", sa.String(length=16), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("records_extracted", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("records_processed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("records_rejected", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("records_written", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("execution_duration", sa.Float(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("execution_environment", sa.String(length=32), server_default="local", nullable=False),
        sa.Column("source_watermark", sa.DateTime(timezone=True), nullable=True),
        sa.Column("target_watermark", sa.DateTime(timezone=True), nullable=True),
        sa.Column("quality_score", sa.Float(), nullable=True),
        sa.Column("triggered_by_user_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "execution_status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED')",
            name="ck_pipeline_runs_status_valid",
        ),
        sa.PrimaryKeyConstraint("pipeline_run_id", name="pk_analytics_meta_pipeline_runs"),
        schema="analytics_meta",
    )
    op.create_index("ix_pipeline_runs_batch_id", "pipeline_runs", ["batch_id"], schema="analytics_meta")
    op.create_index("ix_pipeline_runs_start_time", "pipeline_runs", [sa.text("start_time DESC")], schema="analytics_meta")

    # ── analytics_meta.watermarks ───────────────────────────────────────
    op.create_table(
        "watermarks",
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("last_occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_id", sa.String(length=64), nullable=True),
        sa.Column("last_batch_id", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("source_name", name="pk_analytics_meta_watermarks"),
        schema="analytics_meta",
    )

    # ── dw.dim_user ─────────────────────────────────────────────────────
    op.create_table(
        "dim_user",
        sa.Column("user_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("pseudonymous_user_id", sa.String(length=64), nullable=False),
        sa.Column("user_segment", sa.String(length=32), server_default="standard", nullable=False),
        sa.Column("first_seen_date", sa.Date(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("user_key", name="pk_dw_dim_user"),
        sa.UniqueConstraint("pseudonymous_user_id", name="uq_dw_dim_user_pseudonym"),
        schema="dw",
    )

    # ── dw.dim_date ─────────────────────────────────────────────────────
    op.create_table(
        "dim_date",
        sa.Column("date_key", sa.Integer(), nullable=False),
        sa.Column("full_date", sa.Date(), nullable=False),
        sa.Column("day", sa.SmallInteger(), nullable=False),
        sa.Column("month", sa.SmallInteger(), nullable=False),
        sa.Column("quarter", sa.SmallInteger(), nullable=False),
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("weekday", sa.String(length=12), nullable=False),
        sa.PrimaryKeyConstraint("date_key", name="pk_dw_dim_date"),
        sa.UniqueConstraint("full_date", name="uq_dw_dim_date_full_date"),
        schema="dw",
    )
    op.create_index("ix_dw_dim_date_year_month", "dim_date", ["year", "month"], schema="dw")

    # ── dw.dim_category ─────────────────────────────────────────────────
    op.create_table(
        "dim_category",
        sa.Column("category_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("category_name", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("category_key", name="pk_dw_dim_category"),
        sa.UniqueConstraint("category_name", name="uq_dw_dim_category_name"),
        schema="dw",
    )

    # ── dw.dim_merchant ─────────────────────────────────────────────────
    op.create_table(
        "dim_merchant",
        sa.Column("merchant_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("merchant_name", sa.String(length=120), nullable=False),
        sa.Column("merchant_category", sa.String(length=32), nullable=True),
        sa.PrimaryKeyConstraint("merchant_key", name="pk_dw_dim_merchant"),
        sa.UniqueConstraint("merchant_name", name="uq_dw_dim_merchant_name"),
        schema="dw",
    )
    op.create_index("ix_dw_dim_merchant_cat", "dim_merchant", ["merchant_category"], schema="dw")

    # ── dw.fact_transactions ────────────────────────────────────────────
    op.create_table(
        "fact_transactions",
        sa.Column("transaction_key", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("source_transaction_id", sa.String(length=64), nullable=False),
        sa.Column("user_key", sa.BigInteger(), nullable=False),
        sa.Column("date_key", sa.Integer(), nullable=False),
        sa.Column("category_key", sa.BigInteger(), nullable=False),
        sa.Column("merchant_key", sa.BigInteger(), nullable=False),
        sa.Column("transaction_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("transaction_type", sa.String(length=16), nullable=False),
        sa.Column("currency", sa.String(length=8), server_default="INR", nullable=False),
        sa.Column("fraud_score", sa.Float(), nullable=False),
        sa.Column("risk_level", sa.String(length=12), nullable=False),
        sa.Column("is_flagged", sa.Boolean(), nullable=False),
        sa.Column("source_system", sa.String(length=16), nullable=False),
        sa.Column("batch_id", sa.String(length=64), nullable=False),
        sa.Column("occurred_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("loaded_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_key"], ["dw.dim_user.user_key"], name="fk_dw_fact_user"),
        sa.ForeignKeyConstraint(["date_key"], ["dw.dim_date.date_key"], name="fk_dw_fact_date"),
        sa.ForeignKeyConstraint(["category_key"], ["dw.dim_category.category_key"], name="fk_dw_fact_category"),
        sa.ForeignKeyConstraint(["merchant_key"], ["dw.dim_merchant.merchant_key"], name="fk_dw_fact_merchant"),
        sa.PrimaryKeyConstraint("transaction_key", name="pk_dw_fact_transactions"),
        sa.UniqueConstraint("source_transaction_id", name="uq_dw_fact_source_tx_id"),
        schema="dw",
    )
    op.create_index("ix_dw_fact_date_key", "fact_transactions", ["date_key"], schema="dw")
    op.create_index("ix_dw_fact_user_key", "fact_transactions", ["user_key"], schema="dw")
    op.create_index("ix_dw_fact_category_key", "fact_transactions", ["category_key"], schema="dw")
    op.create_index("ix_dw_fact_flagged", "fact_transactions", ["is_flagged", "date_key"], schema="dw")


def downgrade() -> None:
    op.drop_index("ix_dw_fact_flagged", table_name="fact_transactions", schema="dw")
    op.drop_index("ix_dw_fact_category_key", table_name="fact_transactions", schema="dw")
    op.drop_index("ix_dw_fact_user_key", table_name="fact_transactions", schema="dw")
    op.drop_index("ix_dw_fact_date_key", table_name="fact_transactions", schema="dw")
    op.drop_table("fact_transactions", schema="dw")

    op.drop_index("ix_dw_dim_merchant_cat", table_name="dim_merchant", schema="dw")
    op.drop_table("dim_merchant", schema="dw")
    op.drop_table("dim_category", schema="dw")
    op.drop_index("ix_dw_dim_date_year_month", table_name="dim_date", schema="dw")
    op.drop_table("dim_date", schema="dw")
    op.drop_table("dim_user", schema="dw")

    op.drop_table("watermarks", schema="analytics_meta")
    op.drop_index("ix_pipeline_runs_start_time", table_name="pipeline_runs", schema="analytics_meta")
    op.drop_index("ix_pipeline_runs_batch_id", table_name="pipeline_runs", schema="analytics_meta")
    op.drop_table("pipeline_runs", schema="analytics_meta")

    op.execute("DROP SCHEMA IF EXISTS dw")
    op.execute("DROP SCHEMA IF EXISTS analytics_meta")
