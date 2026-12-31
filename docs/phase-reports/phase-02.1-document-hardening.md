# Phase 2.1 Report — Document Intelligence Hardening

- **Date:** 2026-12-31
- **Decision:** **CONDITIONAL PASS** (targeted hardening complete and unit-tested; live PostgreSQL/pgvector/Redis, mature PDF wheel installation, real OCR engine execution, and online CVE scans remain `BLOCKED` in this offline Windows sandbox).

## 1. Executive Summary

Phase 2.1 executed targeted hardening on top of Phase 2 without redesigning the document workspace or inflating synthetic benchmarks:

1. **Mature PDF parser strategy:** Added [`requirements-documents.txt`](../../requirements-documents.txt) (`pypdf>=5.0,<7.0`, `pdfplumber>=0.11,<1.0`) and updated [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) to install and verify them in CI. [`backend/documents/parsers.py`](../../backend/documents/parsers.py) prefers `pdfplumber` → `pypdf` → `builtin-pdf-synthetic-fallback` (blocked when `DOCUMENT_REQUIRE_MATURE_PDF_PARSER=true`). The custom pure-Python parser is **frozen for trusted synthetic fixtures only**.
2. **Real pluggable OCR adapter:** Added [`backend/documents/ocr.py`](../../backend/documents/ocr.py) (`DisabledOcrAdapter`, `TesseractOcrAdapter`, `PaddleOcrAdapter`, `DoclingOcrAdapter`). Both `pdfplumber` and `pypdf` adapters consistently forward `ocr_backend`. Unavailable engines return explicit `blocked_no_ocr_engine` errors (zero fabricated OCR).
3. **Frozen unseen holdout evaluation:** Preserved the 57-fixture synthetic regression corpus and created a separate **32-document frozen unseen holdout corpus** (`tests/fixtures/holdout_phase2_1/`), evaluated independently without tuning expected labels.
4. **Security & retrieval hardening:**
   - Added cancel/delete race check in `process_document_by_id()` before replacing derived rows.
   - Hardened `retrieve_evidence_chunks()` to enforce `user_id` scoping on both chunk & document, join only the **latest** `DocumentVersion` per document (excluding stale versions/embeddings), and exclude `CANCELLED`/`FAILED` documents. (Found and fixed a missing `func` SQLAlchemy import caught by the new compiled-SQL test.)
   - Corrected deletion terminology in `storage.py`, `DOCUMENT_INTELLIGENCE.md`, and `SECURITY.md`: best-effort zero-overwrite + `unlink()` **does not guarantee physical erasure** on SSDs, CoW filesystems, backups, or snapshots.
   - Confirmed prompt-injection tagging is defense-in-depth only; authorization and tool policies remain strictly independent of document content.

## 2. Evaluation Results (Dev Corpus vs. Frozen Holdout — Reported Separately)

| Corpus | Fixtures | Classification | FY Extraction | Precision | Recall | F1 | Notes |
|---|---|---|---|---|---|---|---|
| **Dev Regression Corpus (Phase 2)** | 57 | `1.000` | `1.000` | `1.000` | `1.000` | `1.000` | Avg `4.61 ms` (`builtin-pdf-synthetic-fallback`) |
| **Frozen Unseen Holdout (Phase 2.1)** | 32 | `27/28 (0.964)` | `21/23 (0.913)` | `1.000` | `0.954` | `0.976` | **6 mismatches preserved unedited:** `ho_f16_alt_1.pdf` FY, `ho_f16_crore_fmt.pdf` TDS, `ho_tax_1.txt` TDS, `ho_tax_6.txt` cls & FY, `ho_csv_desc_cr.csv` credits |

## 3. Infrastructure & Dependency Blockers

- **Offline sandbox:** No outbound network; `pypdf`, `pdfplumber`, `tesseract`, `paddleocr`, and `docling` are not installed in the local Windows `venv`. Runtime execution against those libraries is `BLOCKED` locally (`requirements-documents.txt` wired into CI).
- **Local services:** Docker daemon stopped, WSL2 denied, PostgreSQL (`5432`) and Redis (`6379`) closed. Live HNSW retrieval, Celery retry/idempotency, and concurrent duplicate-upload race tests against real PostgreSQL remain `BLOCKED` locally.
- **Production gate:** `DOCS_REAL_UPLOADS_ENABLED=false` and `DOCUMENT_EXTERNAL_LLM_ENABLED=false` remain enforced.

## 4. Verification Commands

- `.\venv\Scripts\python.exe -m tests.fixtures.generate_phase2_1_holdout` → Exit `0` (32 frozen holdout fixtures).
- `.\venv\Scripts\python.exe -m pytest tests/test_phase2_1_hardening.py tests/test_phase2_documents.py tests/test_phase2_api.py -v --tb=short` → Exit `0` (`16 passed in 4.63s`, after fixing the missing `func` import in `backend/documents/service.py` caught by the new compiled-SQL retrieval test).

## 5. Files Created / Modified

- Created: `requirements-documents.txt`, `backend/documents/ocr.py`, `tests/fixtures/generate_phase2_1_holdout.py`, `tests/test_phase2_1_hardening.py`, `docs/phase-reports/phase-02.1-document-hardening.md`.
- Modified: `backend/documents/parsers.py`, `backend/documents/service.py`, `backend/documents/storage.py`, `backend/settings.py`, `.github/workflows/ci.yml`, `docs/DECISIONS/0003-document-intelligence-architecture.md`, `docs/DOCUMENT_INTELLIGENCE.md`, `docs/EVALUATION.md`, `docs/SECURITY.md`, `docs/IMPLEMENTATION_STATUS.md`.
