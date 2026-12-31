"""phase 6 ml lifecycle: risk alert feedback, model registry metadata, drift reports

Revision ID: 0009_phase6_ml_lifecycle
Revises: 0008_phase5_planning
Create Date: 2026-12-31 21:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_phase6_ml_lifecycle"
down_revision: str | None = "0008_phase5_planning"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "risk_alert_feedback",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("fraud_score", sa.Float(), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=False),
        sa.Column("feedback_status", sa.String(length=24), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "feedback_status IN ('recognized', 'unrecognized', 'false_alert', 'needs_review', 'unresolved')",
            name="risk_feedback_status_valid",
        ),
        sa.CheckConstraint(
            "risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL', 'UNSCORED')",
            name="risk_feedback_level_valid",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_risk_fb_user_id"),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"], ondelete="CASCADE", name="fk_risk_fb_tx_id"),
        sa.PrimaryKeyConstraint("id", name="pk_risk_alert_feedback"),
        sa.UniqueConstraint("user_id", "transaction_id", name="uq_risk_feedback_user_tx"),
    )
    op.create_index("ix_risk_alert_feedback_user_status", "risk_alert_feedback", ["user_id", "feedback_status"])

    op.create_table(
        "ml_model_registry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.String(length=64), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("feature_schema_version", sa.String(length=24), nullable=False),
        sa.Column("policy_version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("artifact_checksums_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("metrics_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('candidate', 'validated', 'active', 'archived')", name="ml_registry_status_valid"),
        sa.PrimaryKeyConstraint("id", name="pk_ml_model_registry"),
        sa.UniqueConstraint("model_version", name="uq_ml_model_registry_version"),
    )

    op.create_table(
        "ml_drift_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("reference_n", sa.Integer(), nullable=False),
        sa.Column("current_n", sa.Integer(), nullable=False),
        sa.Column("score_psi", sa.Float(), nullable=True),
        sa.Column("report_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('insufficient_data', 'stable', 'data_drift_detected', 'score_shift_detected')",
            name="ml_drift_status_valid",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ml_drift_reports"),
    )
    op.create_index("ix_ml_drift_reports_generated", "ml_drift_reports", ["generated_at"])

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'finmind_agent_ro') THEN
                REVOKE ALL ON TABLE risk_alert_feedback, ml_model_registry, ml_drift_reports FROM finmind_agent_ro;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("ml_drift_reports")
    op.drop_table("ml_model_registry")
    op.drop_table("risk_alert_feedback")
