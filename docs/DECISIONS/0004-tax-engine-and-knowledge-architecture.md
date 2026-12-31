# ADR-0004: Phase 3 Authoritative Financial Knowledge Base & Deterministic Tax Engine

- **Status:** Accepted
- **Date:** 2026-12-31
- **Context:** Phase 3 replaces browser-side tax calculations for authenticated users with an authoritative, versioned, deterministic `Decimal`/paise backend financial intelligence engine (`backend/financial/`) and a curated public tax knowledge base separated strictly from private user records.

## Key Architectural Decisions

1. **Zero-float deterministic engine (`backend/financial/tax/`):** All slab tax, standard deduction, HRA Sec 10(13A), Chapter VI-A caps, Sec 87A rebate + marginal relief, surcharge + 25% New Regime cap + surcharge marginal relief, 4% Health & Education Cess, and Sec 288A/288B ₹10 rounding use Python `Decimal` exclusively. LLMs never perform authoritative tax arithmetic.
2. **Versioned rule packages with activation gate (`registry.py`, `versions/`):**
   - `FY 2024-25` (`in-ind-fy2024-25` v`2024.2.0`): `historical` (Finance (No. 2) Act, 2024).
   - `FY 2025-26` (`in-ind-fy2025-26` v`2025.1.0`): `active` default (Finance Act, 2025).
   - `FY 2026-27` (`in-ind-fy2026-27-draft` v`2026.0.0-review`): **`requires_review`** — primary Gazette section-number mapping and Finance Act, 2026 changes could NOT be verified offline; excluded from default authoritative runs (`409 Conflict` unless caller explicitly passes `allow_requires_review=true`).
   - All packages validate slab monotonicity at import time. None report `professional_ca_review_completed=true`.
3. **Explicit capability matrix (`capabilities.py`):** Distinguishes `SUPPORTED`, `PARTIALLY_SUPPORTED`, `UNSUPPORTED` (capital gains, PGBP, foreign income/DTAA, NRI/RNOR, house property), and `REQUIRES_REVIEW`. Unsupported inputs block silent estimation and return `status="unsupported"`.
4. **Evidence-grounded canonical profile (`profile.py`):** Connects Phase 2 `ExtractedFinancialFact` + `FactEvidence` + `ReconciliationFinding`. Materially conflicting facts across documents never get silently resolved (`profile_kwargs[target] = None` + explicit conflict record). Raw bank transactions are never auto-promoted to tax deductions.
5. **Dual-domain RAG separation (`knowledge.py`, Alembic `0006_phase3_tax_kb`):**
   - Domain A (Private): Phase 2 `document_chunks` (tenant-scoped, latest active version only).
   - Domain B (Public): `tax_knowledge_documents` + `tax_knowledge_chunks` (versioned, checksummed, metadata-filtered by `tax_period`, `legislation`, `verification_status`).
   - Private `tax_calculation_records` have `REVOKE ALL` from `finmind_agent_ro`.
6. **Isolated what-if scenarios (`scenarios.py`):** Executes on deep copies and recomputes full tax liability (not naive marginal-rate multiplication), reporting incremental cash commitment. Never mutates saved profiles.
7. **Formula-safe export (`reporting.py`):** CSV audit packs neutralize OWASP formula injection (`=`, `+`, `-`, `@`, `\t`, `\r` prefixed with `'`) and watermark exports as `NOT_AN_OFFICIAL_RETURN`.
8. **Zero new Python dependencies:** Built entirely on existing FastAPI, Pydantic v2, SQLAlchemy, Alembic, `pgvector`, and stdlib `decimal`/`csv`/`hashlib`.

## Consequences

- Authenticated users in `TaxCaView.tsx` execute authoritative backend calculations via `BackendTaxWorkspace.tsx`; Guest Demo Mode stays strictly isolated.
- Phase 4's Unified AI Agent can invoke `/api/financial/*` directly as typed, tenant-scoped tools.
- Live PostgreSQL `pgvector` HNSW search over `tax_knowledge_chunks` and persisted `tax_calculation_records` integration tests remain `BLOCKED` locally until Postgres/Docker run (wired into CI).
