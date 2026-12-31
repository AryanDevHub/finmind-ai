# FinMind AI — Document Intelligence & Financial Evidence Vault (Phase 2)

> Last updated: **2026-12-31** · Design decisions: [ADR-0003](DECISIONS/0003-document-intelligence-architecture.md)

## 1. Overview

FinMind AI's Phase 2 Document Intelligence subsystem (`backend/documents/`) provides:
- **Security-first ingestion** (`/api/documents/upload`): extension allow-list, MIME & magic-byte validation, max file size (`10 MB` PDF / `2 MB` text), max page count (`50`), active PDF JS/Launch blocking, safe filename sanitization, tenant-scoped SHA-256 duplicate detection, and encrypted storage outside the public web root (`EncryptedLocalStorage`, AES-256-GCM `v2:<kid>:`).
- **Tiered parsing** (`parsers.py`, `ocr.py`): prefers mature maintained libraries (`pdfplumber` MIT → `pypdf` BSD-3-Clause, pinned in `requirements-documents.txt`). When `DOCUMENT_REQUIRE_MATURE_PDF_PARSER=true`, refuses to fall back to `builtin-pdf-synthetic-fallback` (frozen for trusted synthetic fixtures only). Pluggable OCR adapters (`tesseract`, `paddleocr`, `docling`) honestly return `ocr_status="blocked_no_ocr_engine"` when absent — **never fabricated**.
- **Deterministic classification** (`classifier.py`): Tier 1 (`form16`, `ais_tis`, `form26as`, `bank_statement`, `salary_slip`, `csv_statement`) and Tier 2 (`rent_receipt`, `health_insurance_receipt`, `investment_proof`, `invoice`), plus explicit `uncertain` and `unsupported` states requiring human confirmation.
- **Structured extraction with evidence** (`extractor.py`): Indian currency/comma (`12,34,567.50`), negative `(Dr)`/`(amt)`, date, and FY/AY normalization into exact `Decimal` + integer paise (`INR`), every fact carrying verbatim source page + quote evidence and cross-field sanity validation (salary double-count, bank balance identity, duplicate txn refs, rent period check).
- **Evidence-driven reconciliation** (`reconciler.py`): Form 16 vs 26AS TDS (multi-employer aggregated per FY), Form 16 vs AIS/TIS TDS, duplicate documents, conflicting FY, bank statement balance mismatch, duplicate txn refs, missing supporting proofs (80D/HRA), and salary vs ledger credit checks.
- **Table-preserving retrieval** (`retrieval.py`, `service.py`): keeps financial tables intact inside single chunks, deduplicates by SHA-256, excludes stale `DocumentVersion` rows and `CANCELLED`/`FAILED` documents, flags prompt-injection patterns (`has_injection_warning=True`), wraps untrusted text in `<untrusted_document_data>` delimiters, and exposes a stable interface for the **Phase 4 Unified AI Agent** (never performs arithmetic via vector similarity).
- **Async processing state machine** (`service.py`, `backend/tasks.py`): `UPLOADED` → `QUEUED` → `PROCESSING` → `REVIEW_REQUIRED` | `COMPLETED` | `FAILED` | `CANCELLED`. Idempotent retries replace unreviewed facts while preserving human-confirmed/corrected records.

## 2. API Endpoints (`/api/documents/*`)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/documents/config` | Runtime flags (`real_uploads_enabled`, `ocr_backend`, `external_llm_enabled`) |
| `POST` | `/api/documents/upload` | Validate, encrypt, store, dedup, queue (`503` while `DOCS_REAL_UPLOADS_ENABLED=false`) |
| `GET` | `/api/documents` | Tenant-scoped list with `doc_type`, `financial_year`, `status_filter`, filename search |
| `GET` | `/api/documents/{id}` | Detail, warnings, extracted pages/tables, facts + evidence, linked findings |
| `GET` | `/api/documents/{id}/status` | Processing & OCR status |
| `POST` | `/api/documents/{id}/metadata` | User confirmation/override of `doc_type` & `financial_year` |
| `POST` | `/api/documents/{id}/facts/{fact_id}/review` | `confirm`, `correct`, or `reject` extracted fact; updates `financial_profiles` |
| `POST` | `/api/documents/{id}/reprocess` | Re-queue idempotent extraction job |
| `POST` | `/api/documents/{id}/cancel` | Cancel pending processing |
| `DELETE` | `/api/documents/{id}` | Delete DB records (cascade) + best-effort zero-overwrite & unlink encrypted blob (not guaranteed physical erasure on SSD/CoW/snapshots) + re-reconcile |
| `GET` | `/api/documents/reconciliation` | Tenant reconciliation findings |
| `POST` | `/api/documents/reconciliation/{finding_id}` | Mark `open` / `resolved` / `dismissed` |
| `POST` | `/api/documents/retrieve` | Metadata-filtered chunk retrieval (Phase 4 agent contract) |

## 3. Privacy & Safety Guarantees

- `DOCS_REAL_UPLOADS_ENABLED=false` by default in unverified/public deployments.
- `DOCUMENT_EXTERNAL_LLM_ENABLED=false` by default (zero raw financial documents sent to Groq or any external LLM).
- Active PDF JS/Launch actions rejected at upload time; embedded prompt-injection directives are detected, flagged, neutralized as data, and never execute instructions or alter roles. Prompt-injection tagging is defense-in-depth only; authorization and tool policies remain strictly independent of document contents.
- Scanned image-only PDFs honestly report `ocr_status="blocked_no_ocr_engine"` until `tesseract`, `paddleocr`, or `docling` is installed in an isolated worker.
- Deletion performs DB cascade + best-effort zero-overwrite and `unlink()` of the encrypted local blob; it **does not guarantee physical erasure** on SSD wear-leveling, copy-on-write filesystems, backups, or snapshots.
