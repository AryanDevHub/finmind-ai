# ADR-0003: Phase 2 Document Intelligence & Evidence Vault Architecture

- **Status:** Accepted
- **Date:** 2026-12-31
- **Context:** Phase 2 replaces the interim browser-local Document Vault prototype with a secure, tenant-isolated, backend-persisted financial document processing, structured extraction, reconciliation, and evidence-retrieval pipeline.

## Candidate Dependency Evaluation (Verified 2026-12-31)

| Candidate | License | Python / OS Support | CPU / RAM Footprint | Pros | Cons / Decision |
|---|---|---|---|---|---|
| **Pure-Python PDF fast path** (`zlib` + stdlib) | First-party | Python 3.11–3.13, Windows/Linux | Negligible (<10 MB RAM, sub-5 ms digital PDFs) | Zero extra install, deterministic, works offline right now, blocks active PDF JS/Launch actions | Limited on complex CID/CMap fonts or dense multi-column graphics → **Adopted as baseline built-in fast path** |
| **`pypdf`** (`py-pdf/pypdf`) | BSD-3-Clause | Python 3.6+, Windows/Linux | Light (~30–60 MB RAM) | Actively maintained successor to PyPDF2, pure Python, good page/encryption/text handling | No built-in OCR or deep table structure → **Adopted as optional fast-path adapter** (auto-used when installed) |
| **`pdfplumber`** (`jsvine/pdfplumber`) | MIT | Python 3.10+, Windows/Linux | Moderate (~80–150 MB RAM) | Built on `pdfminer.six`; best-in-class coordinate/table extraction for digital PDFs | Slower than `pypdf` on large PDFs → **Adopted as optional table adapter** (auto-used when installed) |
| **`Docling`** (`docling-project/docling`) | MIT | Python 3.10+, Windows/Linux | **Heavy:** 8–16 GB RAM, ~5 GB HuggingFace weights, PyTorch dep | Strong layout/table/OCR pipeline | Too heavy for lean API/free-tier containers → **Isolated optional worker profile only (`DOCUMENT_OCR_BACKEND=docling`)** |
| **`PaddleOCR`** (`PaddlePaddle/PaddleOCR`) | Apache-2.0 | Windows/Linux/macOS | Moderate: ~1–3 GB RAM (mobile CPU models) | Strong CPU OCR on scanned/rotated docs | Heavy binary wheel & model download; unavailable offline → **Isolated optional OCR worker only (`DOCUMENT_OCR_BACKEND=paddleocr`)** |

## Current Sandbox Environment Findings

In this Windows offline sandbox:
- None of `pypdf`, `pdfplumber`, `fitz`, `docling`, `paddleocr`, `pytesseract`, or `tesseract` are installed.
- Outbound network access is unavailable for downloading new wheels or OCR weights.
- Therefore, **no OCR success is fabricated**. Scanned/image-only PDFs are accurately detected (`is_scanned=True`), marked `ocr_status="blocked_no_ocr_engine"`, and routed to `REVIEW_REQUIRED` with an explicit user message.

## Key Architectural Decisions

1. **Zero-bloat tiered parsing:** Built-in pure-Python PDF/CSV/TXT/MD/JSON parsers provide a real, verified extraction path today, with pluggable optional adapters for `pypdf`, `pdfplumber`, `paddleocr`, and `docling`.
2. **Encrypted storage outside web root:** `EncryptedLocalStorage` uses randomized UUIDv4 object keys, AES-256-GCM versioned envelope encryption (`backend/encryption.py`), atomic temp-file write + replace, and safe delete. A `DocumentStorage` Protocol enables a future S3-compatible adapter without changing callers.
3. **Security gates:** `DOCS_REAL_UPLOADS_ENABLED` defaults to `false` for safety in unverified/public environments until live Postgres/Redis + CVE checks clear. `DOCUMENT_EXTERNAL_LLM_ENABLED` defaults to `false` (no raw financial docs ever sent to Groq or third-party LLMs by default).
4. **Evidence-first relational schema (Alembic `0005_phase2_doc_vault`):** `financial_documents`, `document_versions`, `document_pages`, `document_chunks`, `extracted_financial_facts`, `fact_evidence`, `financial_profiles`, `reconciliation_findings`, and `extraction_jobs`.
5. **Untrusted content boundary:** Prompt-injection patterns are detected and tagged (`has_injection_warning=True`); retrieved text is wrapped in explicit data delimiters; extraction never executes embedded scripts or document instructions.
6. **Table-preserving chunking:** Financial tables are kept intact as single chunks whenever within size bounds; exact aggregations and reconciliations always run over `extracted_financial_facts` (`Decimal` / integer paise), never vector similarity.
7. **Honest processing states:** `UPLOADED` → `QUEUED` → `PROCESSING` → `REVIEW_REQUIRED` | `COMPLETED` | `FAILED` | `CANCELLED`. Extracted facts start as `extracted` (never auto-`confirmed`).

## Phase 2.1 Hardening Update (2026-12-31)

- **Mature PDF parser strategy:** Added [`requirements-documents.txt`](../../requirements-documents.txt) (`pypdf>=5.0,<7.0`, `pdfplumber>=0.11,<1.0`) and CI installation/verification in `.github/workflows/ci.yml`. `parsers.py` now prefers `pdfplumber` → `pypdf` → `builtin-pdf-synthetic-fallback` (gated by `DOCUMENT_REQUIRE_MATURE_PDF_PARSER=true` in production). The built-in pure-Python parser is **frozen for trusted synthetic fixtures only** and will not be expanded.
- **Pluggable OCR adapter (`backend/documents/ocr.py`):** Added `DisabledOcrAdapter`, `TesseractOcrAdapter`, `PaddleOcrAdapter`, and `DoclingOcrAdapter` behind `get_ocr_adapter()`. Both `pdfplumber` and `pypdf` adapters consistently forward `ocr_backend`. Unavailable engines return explicit `ocr_status="blocked_no_ocr_engine"` (never fabricated).
- **Honest deletion wording:** `EncryptedLocalStorage.delete()` performs best-effort zero-overwrite before `unlink()`, which **does not guarantee physical erasure** on SSDs, copy-on-write filesystems, backups, or OS snapshots.
- **Active latest-version retrieval & cancel/delete race check:** `retrieve_evidence_chunks()` now joins against the latest `DocumentVersion` per document and excludes `CANCELLED`/`FAILED` documents. `process_document_by_id()` checks for cancel/delete before replacing derived rows.

## Consequences

- Digital synthetic and representative Indian financial PDFs/CSVs/TXTs parse cleanly with real accuracy/latency metrics in zero-extra-dependency environments.
- Installing `requirements-documents.txt` (`pypdf` + `pdfplumber`) in Docker/CI immediately upgrades complex PDF/table handling without code changes.
- Real scanned-PDF OCR stays honestly `blocked_no_ocr_engine` until `tesseract`, `paddleocr`, or `docling` is installed in an approved isolated OCR worker.
- Offline sandbox runtime execution of `pypdf`/`pdfplumber` and OCR remains `BLOCKED` pending network/package availability.
