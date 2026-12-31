"""phase 3 tax knowledge base and deterministic calculation records

Revision ID: 0006_phase3_tax_kb
Revises: 0005_phase2_doc_vault
Create Date: 2026-12-31 15:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0006_phase3_tax_kb"
down_revision: str | None = "0005_phase2_doc_vault"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EMBEDDING_DIM = 384


def upgrade() -> None:
    op.create_table(
        "tax_knowledge_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("doc_key", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("issuing_authority", sa.String(length=160), nullable=False),
        sa.Column("source_url", sa.String(length=512), nullable=False),
        sa.Column("legislation", sa.String(length=200), nullable=False),
        sa.Column("section_ref", sa.String(length=120), nullable=False),
        sa.Column("tax_period", sa.String(length=24), nullable=False),
        sa.Column("effective_from", sa.String(length=16), nullable=False),
        sa.Column("effective_to", sa.String(length=16), nullable=True),
        sa.Column("content_checksum", sa.String(length=64), nullable=False),
        sa.Column("parser_version", sa.String(length=48), nullable=False),
        sa.Column("verification_status", sa.String(length=24), nullable=False),
        sa.Column("superseded_by_key", sa.String(length=80), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "verification_status IN ('verified_summary', 'historical', 'requires_review', 'superseded')",
            name="kb_status_valid",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tax_knowledge_documents"),
        sa.UniqueConstraint("doc_key", name="uq_tax_knowledge_documents_doc_key"),
    )
    op.create_index("ix_tax_kb_docs_period_status", "tax_knowledge_documents", ["tax_period", "verification_status"])

    op.create_table(
        "tax_knowledge_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("tax_period", sa.String(length=24), nullable=False),
        sa.Column("section_ref", sa.String(length=120), nullable=False),
        sa.Column("text_content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding", Vector(_EMBEDDING_DIM), nullable=True),
        sa.ForeignKeyConstraint(["document_id"], ["tax_knowledge_documents.id"], ondelete="CASCADE", name="fk_tax_kb_chunks_doc_id"),
        sa.PrimaryKeyConstraint("id", name="pk_tax_knowledge_chunks"),
        sa.UniqueConstraint("document_id", "content_hash", name="uq_tax_kb_chunks_doc_hash"),
    )
    op.create_index("ix_tax_knowledge_chunks_document_id", "tax_knowledge_chunks", ["document_id"])
    op.create_index("ix_tax_knowledge_chunks_tax_period", "tax_knowledge_chunks", ["tax_period"])
    op.create_index(
        "ix_tax_kb_chunks_embedding_hnsw",
        "tax_knowledge_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "tax_calculation_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("calculation_id", sa.String(length=48), nullable=False),
        sa.Column("financial_year", sa.String(length=16), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("regime", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("total_tax_liability", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("input_snapshot_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result_snapshot_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('computed', 'incomplete', 'unsupported', 'requires_review')",
            name="tax_calc_status_valid",
        ),
        sa.CheckConstraint(
            "regime IN ('new', 'old', 'comparison')",
            name="tax_calc_regime_valid",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_tax_calc_records_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_tax_calculation_records"),
    )
    op.create_index("ix_tax_calculation_records_calculation_id", "tax_calculation_records", ["calculation_id"])
    op.create_index(
        "ix_tax_calc_records_user_fy_created",
        "tax_calculation_records",
        ["user_id", "financial_year", sa.text("created_at DESC")],
    )

    # Ensure restricted SQL agent role never reads private tenant tax snapshots
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'finmind_agent_ro') THEN
                REVOKE ALL ON TABLE tax_calculation_records FROM finmind_agent_ro;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_index("ix_tax_calc_records_user_fy_created", table_name="tax_calculation_records")
    op.drop_index("ix_tax_calculation_records_calculation_id", table_name="tax_calculation_records")
    op.drop_table("tax_calculation_records")

    op.drop_index("ix_tax_kb_chunks_embedding_hnsw", table_name="tax_knowledge_chunks")
    op.drop_index("ix_tax_knowledge_chunks_tax_period", table_name="tax_knowledge_chunks")
    op.drop_index("ix_tax_knowledge_chunks_document_id", table_name="tax_knowledge_chunks")
    op.drop_table("tax_knowledge_chunks")

    op.drop_index("ix_tax_kb_docs_period_status", table_name="tax_knowledge_documents")
    op.drop_table("tax_knowledge_documents")
