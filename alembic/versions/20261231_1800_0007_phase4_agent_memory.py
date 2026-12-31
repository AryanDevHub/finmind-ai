"""phase 4 unified agent conversation memory and execution traces

Revision ID: 0007_phase4_agent_memory
Revises: 0006_phase3_tax_kb
Create Date: 2026-12-31 18:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_phase4_agent_memory"
down_revision: str | None = "0006_phase3_tax_kb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("active_financial_year", sa.String(length=16), nullable=True),
        sa.Column("active_document_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("summary_text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_agent_convs_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_agent_conversations"),
    )
    op.create_index("ix_agent_convs_user_updated", "agent_conversations", ["user_id", sa.text("updated_at DESC")])

    op.create_table(
        "agent_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.String(length=48), nullable=True),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("origin", sa.String(length=24), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant', 'system')", name="agent_msg_role_valid"),
        sa.CheckConstraint("origin IN ('user_statement', 'model_explanation', 'verified_tool')", name="agent_msg_origin_valid"),
        sa.ForeignKeyConstraint(["conversation_id"], ["agent_conversations.id"], ondelete="CASCADE", name="fk_agent_msgs_conv_id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_agent_msgs_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_agent_messages"),
    )
    op.create_index("ix_agent_messages_user_id", "agent_messages", ["user_id"])
    op.create_index("ix_agent_msgs_conv_created", "agent_messages", ["conversation_id", "created_at"])

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.String(length=48), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("execution_mode", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("agent_version", sa.String(length=24), nullable=False),
        sa.Column("prompt_version", sa.String(length=24), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("output_tokens", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("verification_passed", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('completed', 'partial', 'clarification_required', 'refused', 'failed', 'cancelled', 'unavailable')",
            name="agent_run_status_valid",
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["agent_conversations.id"], ondelete="SET NULL", name="fk_agent_runs_conv_id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_agent_runs_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_agent_runs"),
        sa.UniqueConstraint("run_id", name="uq_agent_runs_run_id"),
    )
    op.create_index("ix_agent_runs_user_created", "agent_runs", ["user_id", sa.text("created_at DESC")])

    op.create_table(
        "agent_tool_executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.String(length=48), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(length=48), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_agent_tool_exec_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_agent_tool_executions"),
    )
    op.create_index("ix_agent_tool_exec_run", "agent_tool_executions", ["run_id"])
    op.create_index("ix_agent_tool_executions_user_id", "agent_tool_executions", ["user_id"])

    op.create_table(
        "agent_feedback",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.String(length=48), nullable=False),
        sa.Column("rating", sa.String(length=8), nullable=False),
        sa.Column("note", sa.String(length=400), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("rating IN ('up', 'down')", name="agent_fb_rating_valid"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_agent_fb_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_agent_feedback"),
    )
    op.create_index("ix_agent_feedback_run_id", "agent_feedback", ["run_id"])
    op.create_index("ix_agent_feedback_user_id", "agent_feedback", ["user_id"])

    # Block restricted SQL agent role from reading private conversation history / runs
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'finmind_agent_ro') THEN
                REVOKE ALL ON TABLE agent_conversations, agent_messages, agent_runs, agent_tool_executions, agent_feedback FROM finmind_agent_ro;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("agent_feedback")
    op.drop_table("agent_tool_executions")
    op.drop_table("agent_runs")
    op.drop_table("agent_messages")
    op.drop_table("agent_conversations")
