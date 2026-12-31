"""phase 2 document intelligence and evidence vault

Revision ID: 0005_phase2_doc_vault
Revises: 0004_phase1_rbac_audit
Create Date: 2026-12-31 12:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0005_phase2_doc_vault"
down_revision: str | None = "0004_phase1_rbac_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EMBEDDING_DIM = 384


def upgrade() -> None:
    op.create_table(
        "financial_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("original_filename", sa.String(length=160), nullable=False),
        sa.Column("mime_type", sa.String(length=80), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=256), nullable=False),
        sa.Column("page_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("doc_type", sa.String(length=40), server_default=sa.text("'uncertain'"), nullable=False),
        sa.Column("classification_confidence", sa.Float(), server_default=sa.text("0"), nullable=False),
        sa.Column("needs_type_confirmation", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("financial_year", sa.String(length=16), nullable=True),
        sa.Column("status", sa.String(length=24), server_default=sa.text("'UPLOADED'"), nullable=False),
        sa.Column("ocr_status", sa.String(length=32), server_default=sa.text("'not_required'"), nullable=False),
        sa.Column("parser_used", sa.String(length=40), nullable=True),
        sa.Column("parser_version", sa.String(length=40), nullable=True),
        sa.Column("is_synthetic_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("has_injection_warning", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("warnings_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("duplicate_of_id", sa.Uuid(), nullable=True),
        sa.Column("error_message", sa.String(length=400), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('UPLOADED', 'QUEUED', 'PROCESSING', 'REVIEW_REQUIRED', 'COMPLETED', 'FAILED', 'CANCELLED')",
            name="doc_status_valid",
        ),
        sa.ForeignKeyConstraint(["duplicate_of_id"], ["financial_documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index("ix_financial_documents_user_created", "financial_documents", ["user_id", sa.text("created_at DESC")])
    op.create_index("ix_financial_documents_user_sha256", "financial_documents", ["user_id", "sha256_hash"])
    op.create_index("ix_financial_documents_user_type_fy", "financial_documents", ["user_id", "doc_type", "financial_year"])

    op.create_table(
        "document_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=256), nullable=False),
        sa.Column("parser_used", sa.String(length=40), nullable=True),
        sa.Column("parser_version", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["financial_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "version_number", name="uq_document_versions_doc_ver"),
    )
    op.create_index(op.f("ix_document_versions_document_id"), "document_versions", ["document_id"])
    op.create_index(op.f("ix_document_versions_user_id"), "document_versions", ["user_id"])

    op.create_table(
        "document_pages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("text_content", sa.Text(), nullable=False),
        sa.Column("tables_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("has_images", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("rotation_degrees", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_scanned", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["financial_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["version_id"], ["document_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id", "page_number", name="uq_document_pages_ver_page"),
    )
    op.create_index(op.f("ix_document_pages_document_id"), "document_pages", ["document_id"])
    op.create_index(op.f("ix_document_pages_version_id"), "document_pages", ["version_id"])
    op.create_index(op.f("ix_document_pages_user_id"), "document_pages", ["user_id"])

    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("section_type", sa.String(length=16), nullable=False),
        sa.Column("doc_type", sa.String(length=40), nullable=False),
        sa.Column("financial_year", sa.String(length=16), nullable=True),
        sa.Column("text_content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("has_injection_warning", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("embedding", Vector(_EMBEDDING_DIM), nullable=True),
        sa.ForeignKeyConstraint(["document_id"], ["financial_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["version_id"], ["document_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id", "content_hash", name="uq_document_chunks_ver_hash"),
    )
    op.create_index("ix_document_chunks_user_type_fy", "document_chunks", ["user_id", "doc_type", "financial_year"])
    op.create_index(
        "ix_document_chunks_embedding_hnsw",
        "document_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "extracted_financial_facts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("doc_type", sa.String(length=40), nullable=False),
        sa.Column("financial_year", sa.String(length=16), nullable=True),
        sa.Column("field_key", sa.String(length=64), nullable=False),
        sa.Column("raw_value", sa.String(length=300), nullable=False),
        sa.Column("normalized_amount", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("normalized_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("normalized_text", sa.String(length=300), nullable=True),
        sa.Column("normalized_date", sa.Date(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=True),
        sa.Column("extraction_method", sa.String(length=40), nullable=False),
        sa.Column("parser_version", sa.String(length=40), nullable=False),
        sa.Column("validation_status", sa.String(length=20), server_default=sa.text("'extracted'"), nullable=False),
        sa.Column("validation_note", sa.String(length=400), nullable=True),
        sa.Column("confirmation_status", sa.String(length=20), server_default=sa.text("'unreviewed'"), nullable=False),
        sa.Column("user_corrected_value", sa.String(length=200), nullable=True),
        sa.Column("confidence", sa.Float(), server_default=sa.text("0.7"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "validation_status IN ('missing', 'extracted', 'confirmed', 'conflicting', 'rejected', 'unsupported')",
            name="fact_validation_valid",
        ),
        sa.CheckConstraint(
            "confirmation_status IN ('unreviewed', 'confirmed', 'corrected', 'rejected')",
            name="fact_confirmation_valid",
        ),
        sa.ForeignKeyConstraint(["document_id"], ["financial_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["version_id"], ["document_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_extracted_facts_user_fy_key", "extracted_financial_facts", ["user_id", "financial_year", "field_key"])

    op.create_table(
        "fact_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("fact_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("quote", sa.String(length=500), nullable=False),
        sa.Column("table_row", sa.Integer(), nullable=True),
        sa.Column("table_col", sa.Integer(), nullable=True),
        sa.Column("char_start", sa.Integer(), nullable=True),
        sa.Column("char_end", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["fact_id"], ["extracted_financial_facts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "financial_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year", sa.String(length=16), nullable=False),
        sa.Column("confirmed_facts_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "financial_year", name="uq_financial_profiles_user_fy"),
    )

    op.create_table(
        "reconciliation_findings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("finding_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("field_key", sa.String(length=64), nullable=True),
        sa.Column("financial_year", sa.String(length=16), nullable=True),
        sa.Column("computed_difference", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("suggested_action", sa.Text(), nullable=False),
        sa.Column("resolution_status", sa.String(length=16), server_default=sa.text("'open'"), nullable=False),
        sa.Column("resolution_note", sa.String(length=400), nullable=True),
        sa.Column("referenced_fact_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("referenced_doc_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("evidence_quotes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("severity IN ('info', 'warning', 'high', 'critical')", name="finding_severity_valid"),
        sa.CheckConstraint("resolution_status IN ('open', 'resolved', 'dismissed')", name="finding_resolution_valid"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reconciliation_findings_user_status", "reconciliation_findings", ["user_id", "resolution_status"])

    op.create_table(
        "extraction_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default=sa.text("'QUEUED'"), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.String(length=400), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('UPLOADED', 'QUEUED', 'PROCESSING', 'REVIEW_REQUIRED', 'COMPLETED', 'FAILED', 'CANCELLED')",
            name="job_status_valid",
        ),
        sa.ForeignKeyConstraint(["document_id"], ["financial_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    # Explicitly revoke all access on new sensitive tables from the read-only SQL agent role.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'finmind_agent_ro') THEN
                REVOKE ALL ON financial_documents, document_versions, document_pages, document_chunks,
                    extracted_financial_facts, fact_evidence, financial_profiles,
                    reconciliation_findings, extraction_jobs FROM finmind_agent_ro;
            END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    op.drop_table("extraction_jobs")
    op.drop_index("ix_reconciliation_findings_user_status", table_name="reconciliation_findings")
    op.drop_table("reconciliation_findings")
    op.drop_table("financial_profiles")
    op.drop_table("fact_evidence")
    op.drop_index("ix_extracted_facts_user_fy_key", table_name="extracted_financial_facts")
    op.drop_table("extracted_financial_facts")
    op.drop_index("ix_document_chunks_embedding_hnsw", table_name="document_chunks", postgresql_using="hnsw")
    op.drop_index("ix_document_chunks_user_type_fy", table_name="document_chunks")
    op.drop_table("document_chunks")
    op.drop_table("document_pages")
    op.drop_table("document_versions")
    op.drop_index("ix_financial_documents_user_type_fy", table_name="financial_documents")
    op.drop_index("ix_financial_documents_user_sha256", table_name="financial_documents")
    op.drop_index("ix_financial_documents_user_created", table_name="financial_documents")
    op.drop_table("financial_documents")
