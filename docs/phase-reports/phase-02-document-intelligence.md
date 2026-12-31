# Phase 2 Report — Intelligent Document Processing & Financial Evidence Vault

- **Date:** 2026-12-31
- **Decision:** **CONDITIONAL PASS** (all Phase 2 backend, database migration DDL, 57-fixture synthetic evaluation, and 3-pane React workspace components are implemented and unit-tested; live PostgreSQL/pgvector/Redis end-to-end execution, real scanned-PDF OCR, and online CVE scans remain **BLOCKED** locally).
- **No Phase 3+ work was started.**

## 1. Executive Summary

Built a real, security-first, tenant-isolated backend Document Intelligence & Financial Evidence Vault (`backend/documents/`) backed by Alembic migration `0005_phase2_doc_vault` and a 3-pane React workspace (`DocumentsWorkspace.tsx`), while keeping `DOCS_REAL_UPLOADS_ENABLED=false` and `DOCUMENT_EXTERNAL_LLM_ENABLED=false` by default until live Postgres/Redis CI clears.

## 2. Dependency Comparison & Selection

See [ADR-0003](../DECISIONS/0003-document-intelligence-architecture.md). None of `pypdf`, `pdfplumber`, `fitz`, `docling`, `paddleocr`, `pytesseract`, or `tesseract` are installed in this offline Windows sandbox. Accordingly:
- **Adopted baseline:** Built-in zero-dependency pure-Python PDF 1.4/1.5 content-stream parser (`FlateDecode`, `BT`/`ET`, `Tj`/`TJ`, octal/hex/UTF-16BE, `/Encrypt`, `/Rotate`, image-only scan detection) + CSV/TXT/MD/JSON parsers.
- **Pluggable fast path:** Automatic `pypdf` adapter hook when installed (BSD-3-Clause).
- **Optional heavy OCR worker:** `DOCUMENT_OCR_BACKEND=none|paddleocr|docling` (Apache-2.0 / MIT). **Zero fake OCR:** scanned PDFs honestly return `ocr_status="blocked_no_ocr_engine"` and `status="REVIEW_REQUIRED"`.

## 3. Architecture & Database Schema

- **Package:** `backend/documents/{__init__,schemas,storage,validation,parsers,classifier,extractor,reconciler,retrieval,service,router}.py` + Celery task `finmind.process_document` in `backend/tasks.py`.
- **Migration:** `alembic/versions/20261231_1200_0005_phase2_document_vault.py` adding 9 normalized tables (`financial_documents`, `document_versions`, `document_pages`, `document_chunks` w/ `vector(384)` HNSW index, `extracted_financial_facts` w/ `NUMERIC(14,2)` & `BIGINT` paise, `fact_evidence`, `financial_profiles`, `reconciliation_findings`, `extraction_jobs`) + explicit `REVOKE ALL` from `finmind_agent_ro`.
- **Processing state machine:** `UPLOADED` → `QUEUED` → `PROCESSING` → `REVIEW_REQUIRED` | `COMPLETED` | `FAILED` | `CANCELLED`. Idempotent retries replace unreviewed facts while preserving human-confirmed/corrected values.

## 4. Security Boundaries

- Extension allow-list (`.pdf`, `.csv`, `.txt`, `.md`, `.json`), MIME & magic-byte validation, max size (`10 MB` PDF / `2 MB` text), max `50` pages, zip-bomb decompression cap (`12 MB`), active PDF `/JavaScript`/`/JS`/`/Launch` rejection, safe filename sanitization.
- Randomized UUIDv4 storage keys outside web root, AES-256-GCM versioned envelope encryption (`v2:<kid>:`), atomic temp-file writes, path-traversal guard, zero-overwrite + unlink deletion.
- Tenant-scoped SHA-256 dedup & ownership checks on every document/fact/finding/chunk query.
- Prompt-injection detection (`has_injection_warning=True`) + `<untrusted_document_data>` delimiters.
- `DOCS_REAL_UPLOADS_ENABLED=false` and `DOCUMENT_EXTERNAL_LLM_ENABLED=false` by default.

## 5. Supported Document Types (Tier 1 & Tier 2)

- **Tier 1:** `form16`, `ais_tis`, `form26as`, `bank_statement`, `salary_slip`, `csv_statement`.
- **Tier 2:** `rent_receipt`, `health_insurance_receipt`, `investment_proof`, `invoice`.
- **Explicit fallback states:** `uncertain`, `unsupported`.

## 6. Actual Tests, Commands & Measured Results

| Command | Exit | Result | Tier |
|---|---|---|---|
| `.\venv\Scripts\python.exe tests/fixtures/generate_phase2_corpus.py` | `0` | Generated **57** watermarked synthetic fixtures | Fixture build |
| `.\venv\Scripts\alembic.exe upgrade head --sql` & `0004:head --sql` | `0` | **`CLEAN_EXIT=0 INCR_EXIT=0`** | `UNIT_TESTED` (Offline DDL) |
| Initial `pytest tests/test_phase2_documents.py tests/test_phase2_api.py` | `1` | Caught **2 real bugs**: `u/s 17(1)` parsed as `17.0` (`F1=0.883`), and `"cr"` substring matched `"desCRiption"` in CSV headers! | Diagnostic |
| Final `.\venv\Scripts\python.exe -m pytest tests/test_phase2_documents.py tests/test_phase2_api.py tests/test_phase1_security.py tests/test_de_api.py tests/test_sql_guard.py -v -s --tb=short` | `0` | **`74 passed` (`37.81s`)** | `UNIT_TESTED` |
| `npm --prefix web test -- --run` | `0` | **`7/7 files, 60/60 tests passed` (`32.98s`)** | `UNIT_TESTED` |
| `npm --prefix web run build` | `0` | **PASS (`20.94s`)**, `tsc --noEmit` clean; `index-eXstkb1Z.js` `1,020.67 kB` (`288.71 kB` gzip) | `UNIT_TESTED` |

### Measured Synthetic Benchmark (57 Fixtures — NOT Real-World Noisy PDF Accuracy)
- **Classification accuracy:** `1.000`
- **Financial Year accuracy (incl. AY→FY):** `1.000`
- **Field-level Precision / Recall / F1:** `1.000` / `1.000` / `1.000`
- **Average parse latency:** **`6.07 ms` / document**
- **Prompt-injection detection:** `2/2` malicious fixtures flagged
- **Honest OCR boundary:** `2/2` scanned/rotated image-only PDFs flagged `is_scanned=True` & `ocr_status="blocked_no_ocr_engine"`

*(Not executed: live Postgres/pgvector/Redis end-to-end doc ingestion & Celery worker execution, real OCR on scanned PDFs, live browser UI screenshots — no running DB/backend/Docker daemon locally.)*

## 7. Known Limitations

1. Scanned/image-only PDF OCR is `blocked_no_ocr_engine` in this offline sandbox.
2. Live Postgres/pgvector HNSW retrieval, Celery `finmind.process_document` execution, and encrypted disk round-trip via API remain unverified until CI/Docker runs.
3. Built-in pure-Python PDF parser targets representative digital PDFs; complex CID/CMap fonts or dense multi-column layouts benefit from installing `pypdf` + `pdfplumber` in Docker/CI.
4. `index-eXstkb1Z.js` is `1,020.67 kB` (code-splitting scheduled for Phase 8).
5. `DocumentsWorkspace.tsx` has not yet been visually screenshotted against a running backend.

## 8. Files Created / Modified

**Created:** `backend/documents/{__init__,schemas,storage,validation,parsers,classifier,extractor,reconciler,retrieval,service,router}.py`, `alembic/versions/20261231_1200_0005_phase2_document_vault.py`, `tests/fixtures/generate_phase2_corpus.py`, `tests/fixtures/documents_phase2/*` (57 fixtures + manifest), `tests/test_phase2_documents.py`, `tests/test_phase2_api.py`, `web/src/lib/documentsApi.ts`, `web/src/components/DocumentsWorkspace.tsx`, `docs/DECISIONS/0003-document-intelligence-architecture.md`, `docs/DOCUMENT_INTELLIGENCE.md`, `docs/phase-reports/phase-02-document-intelligence.md`.
**Modified:** `backend/{settings,database,main,tasks}.py`, `web/src/components/TaxCaView.tsx`, `docs/{ARCHITECTURE,DATA_CARD,EVALUATION,IMPLEMENTATION_STATUS,SECURITY,V2_ROADMAP}.md`.

## 9. Suggested Git Commit Message

`feat(documents): Phase 2 encrypted evidence vault, PDF/CSV parser, extraction, reconciliation & 3-pane UI`

## 10. Decision

**CONDITIONAL PASS** — ready for Phase 3 (**Versioned Financial Knowledge Base & Deterministic Tax Engine**) once approved. Keep `DOCS_REAL_UPLOADS_ENABLED=false` in public deployments until live Postgres/Redis CI and online CVE scans pass. I have stopped here and will not start Phase 3 automatically.
