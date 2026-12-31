"""phase 5 financial planning, recurring patterns, scenarios and proactive insights

Revision ID: 0008_phase5_planning
Revises: 0007_phase4_agent_memory
Create Date: 2026-12-31 20:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_phase5_planning"
down_revision: str | None = "0007_phase4_agent_memory"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "financial_goals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("target_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("allocated_balance", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("planned_monthly_contribution", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("expected_annual_return_pct", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("priority IN ('essential', 'high', 'medium', 'low')", name="goal_priority_valid"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_fin_goals_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_financial_goals"),
    )
    op.create_index("ix_financial_goals_user_priority", "financial_goals", ["user_id", "priority"])

    op.create_table(
        "recurring_transaction_patterns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("pattern_key", sa.String(length=48), nullable=False),
        sa.Column("merchant_normalized", sa.String(length=64), nullable=False),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("cadence", sa.String(length=16), nullable=False),
        sa.Column("average_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("classification", sa.String(length=32), nullable=False),
        sa.Column("user_confirmed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_seen_date", sa.Date(), nullable=False),
        sa.Column("next_expected_date", sa.Date(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_recurring_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_recurring_transaction_patterns"),
        sa.UniqueConstraint("user_id", "pattern_key", name="uq_recurring_user_key"),
    )
    op.create_index("ix_recurring_transaction_patterns_user_id", "recurring_transaction_patterns", ["user_id"])

    op.create_table(
        "loan_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("principal", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("annual_interest_rate_pct", sa.Numeric(precision=6, scale=3), nullable=False),
        sa.Column("tenure_months", sa.Integer(), nullable=False),
        sa.Column("extra_monthly_payment", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_loan_profiles_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_loan_profiles"),
    )
    op.create_index("ix_loan_profiles_user_id", "loan_profiles", ["user_id"])

    op.create_table(
        "saved_financial_scenarios",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("input_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_saved_scen_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_saved_financial_scenarios"),
    )
    op.create_index("ix_saved_financial_scenarios_user_id", "saved_financial_scenarios", ["user_id"])

    op.create_table(
        "financial_insights",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=48), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("period_label", sa.String(length=16), nullable=False),
        sa.Column("impact_amount", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("suggested_action", sa.Text(), nullable=False),
        sa.Column("evidence_ids_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("resolution_status", sa.String(length=16), nullable=False),
        sa.Column("snoozed_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("severity IN ('info', 'warning', 'high', 'critical')", name="insight_severity_valid"),
        sa.CheckConstraint("resolution_status IN ('open', 'snoozed', 'dismissed', 'resolved')", name="insight_resolution_valid"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_fin_insights_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_financial_insights"),
        sa.UniqueConstraint("user_id", "fingerprint", name="uq_financial_insights_user_fp"),
    )
    op.create_index("ix_financial_insights_user_status", "financial_insights", ["user_id", "resolution_status"])

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("min_severity", sa.String(length=16), nullable=False),
        sa.Column("cooldown_hours", sa.Integer(), nullable=False),
        sa.Column("muted_event_types_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_notif_prefs_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_notification_preferences"),
        sa.UniqueConstraint("user_id", name="uq_notification_preferences_user_id"),
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'finmind_agent_ro') THEN
                REVOKE ALL ON TABLE financial_goals, recurring_transaction_patterns, loan_profiles, saved_financial_scenarios, financial_insights, notification_preferences FROM finmind_agent_ro;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("notification_preferences")
    op.drop_table("financial_insights")
    op.drop_table("saved_financial_scenarios")
    op.drop_table("loan_profiles")
    op.drop_table("recurring_transaction_patterns")
    op.drop_table("financial_goals")
