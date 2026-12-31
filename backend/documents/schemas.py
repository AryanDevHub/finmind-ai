"""schemas.py — Strict Pydantic v2 schemas for Phase 2 Document Intelligence & Evidence Vault."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated

DocStatus = Literal[
    "UPLOADED",
    "QUEUED",
    "PROCESSING",
    "REVIEW_REQUIRED",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
]

DocType = Literal[
    "form16",
    "ais_tis",
    "form26as",
    "bank_statement",
    "salary_slip",
    "csv_statement",
    "rent_receipt",
    "health_insurance_receipt",
    "investment_proof",
    "invoice",
    "unsupported",
    "uncertain",
]

FactStatus = Literal[
    "missing",
    "extracted",
    "confirmed",
    "conflicting",
    "rejected",
    "unsupported",
]

ConfirmationStatus = Literal["unreviewed", "confirmed", "corrected", "rejected"]
OCRStatus = Literal["not_required", "blocked_no_ocr_engine", "completed", "failed"]
FindingSeverity = Literal["info", "warning", "high", "critical"]
FindingResolution = Literal["open", "resolved", "dismissed"]

# Tier categorization for transparent coverage reporting
TIER1_DOC_TYPES = frozenset({"form16", "ais_tis", "form26as", "bank_statement", "salary_slip", "csv_statement"})
TIER2_DOC_TYPES = frozenset({"rent_receipt", "health_insurance_receipt", "investment_proof", "invoice"})


class ParsedTable(BaseModel):
    page_number: int
    headers: list[str]
    rows: list[list[str]]
    raw_text: str


class ParsedPage(BaseModel):
    page_number: int
    text: str
    tables: list[ParsedTable] = Field(default_factory=list)
    has_images: bool = False
    rotation_degrees: int = 0
    is_scanned: bool = False


class ParsedDocument(BaseModel):
    parser_used: str
    parser_version: str
    page_count: int
    pages: list[ParsedPage]
    full_text: str
    is_encrypted: bool = False
    is_corrupted: bool = False
    is_scanned: bool = False
    has_active_content: bool = False
    active_content_flags: list[str] = Field(default_factory=list)
    ocr_status: OCRStatus = "not_required"
    parse_warnings: list[str] = Field(default_factory=list)
    duration_ms: float = 0.0


class ClassificationResult(BaseModel):
    doc_type: DocType
    confidence: float = Field(ge=0.0, le=1.0)
    needs_confirmation: bool
    reasons: list[str] = Field(default_factory=list)


class EvidenceSpan(BaseModel):
    page_number: int = Field(ge=1)
    quote: str = Field(max_length=500)
    table_row: int | None = None
    table_col: int | None = None
    char_start: int | None = None
    char_end: int | None = None


class ExtractedFactDraft(BaseModel):
    field_key: str
    doc_type: DocType
    financial_year: str | None = None
    raw_value: str
    normalized_amount: Decimal | None = None
    normalized_amount_paise: int | None = None
    normalized_text: str | None = None
    normalized_date: date | None = None
    currency: str | None = "INR"
    extraction_method: str
    parser_version: str
    validation_status: FactStatus = "extracted"
    validation_note: str | None = None
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    evidence: EvidenceSpan


class ReconciliationFindingDraft(BaseModel):
    finding_type: str
    severity: FindingSeverity
    field_key: str | None = None
    financial_year: str | None = None
    computed_difference: Decimal | None = None
    currency: str | None = "INR"
    explanation: str
    suggested_action: str
    referenced_fact_ids: list[str] = Field(default_factory=list)
    referenced_doc_ids: list[str] = Field(default_factory=list)
    evidence_quotes: list[str] = Field(default_factory=list)


class DocumentChunkDraft(BaseModel):
    chunk_index: int
    page_number: int
    section_type: Literal["text", "table", "header"]
    doc_type: DocType
    financial_year: str | None = None
    text: str
    content_hash: str
    has_injection_warning: bool = False


class RetrievalHit(BaseModel):
    chunk_id: str
    document_id: str
    doc_title: str
    doc_type: DocType
    financial_year: str | None
    page_number: int
    section_type: str
    text: str
    score: float
    retrieval_mode: Literal["hybrid", "fts", "vector", "keyword"]
    has_injection_warning: bool = False


# ── API Request / Response Schemas ────────────────────────────────────────
class FactEvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    page_number: int
    quote: str
    table_row: int | None = None
    table_col: int | None = None


class ExtractedFactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    version_id: uuid.UUID
    doc_type: str
    financial_year: str | None = None
    field_key: str
    raw_value: str
    normalized_amount: float | None = None
    normalized_amount_paise: int | None = None
    normalized_text: str | None = None
    normalized_date: date | None = None
    currency: str | None = None
    extraction_method: str
    parser_version: str
    validation_status: str
    validation_note: str | None = None
    confirmation_status: str
    user_corrected_value: str | None = None
    confidence: float
    created_at: datetime
    updated_at: datetime
    evidence: list[FactEvidenceOut] = Field(default_factory=list)


class FactReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["confirm", "correct", "reject"]
    corrected_value: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)] | None = None


class DocumentMetadataUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_type: DocType | None = None
    financial_year: Annotated[str, StringConstraints(pattern=r"^FY\s*\d{4}-\d{2}$")] | None = None


class ReconciliationFindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    finding_type: str
    severity: str
    field_key: str | None = None
    financial_year: str | None = None
    computed_difference: float | None = None
    currency: str | None = None
    explanation: str
    suggested_action: str
    resolution_status: str
    referenced_fact_ids: list[str] = Field(default_factory=list)
    referenced_doc_ids: list[str] = Field(default_factory=list)
    evidence_quotes: list[str] = Field(default_factory=list)
    created_at: datetime


class FindingResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution_status: Literal["open", "resolved", "dismissed"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)] | None = None


class DocumentSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    page_count: int
    doc_type: str
    classification_confidence: float
    needs_type_confirmation: bool
    financial_year: str | None = None
    status: str
    ocr_status: str
    is_synthetic_demo: bool
    has_injection_warning: bool
    duplicate_of_id: uuid.UUID | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class DocumentDetailOut(DocumentSummaryOut):
    sha256_hash: str
    parser_used: str | None = None
    parser_version: str | None = None
    warnings: list[str] = Field(default_factory=list)
    pages: list[dict[str, Any]] = Field(default_factory=list)
    facts: list[ExtractedFactOut] = Field(default_factory=list)
    findings: list[ReconciliationFindingOut] = Field(default_factory=list)


class DocumentUploadResponse(BaseModel):
    document: DocumentSummaryOut
    duplicate_detected: bool = False
    job_id: uuid.UUID | None = None
    queued: bool = False
    message: str


class DocumentRetrievalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    doc_type: DocType | None = None
    financial_year: Annotated[str, StringConstraints(pattern=r"^FY\s*\d{4}-\d{2}$")] | None = None
    top_k: int = Field(default=6, ge=1, le=20)
