# Phase 3 Report — Authoritative Financial Knowledge Base & Deterministic Tax Engine

- **Date:** 2026-12-31
- **Decision:** **CONDITIONAL PASS** (backend deterministic tax engine, versioned rule packages, dual-domain knowledge base, Alembic `0006` offline DDL, React backend Tax Workspace, 100+ tax scenarios, and 52-question KB retrieval benchmark are implemented and passing; **live PostgreSQL/pgvector/Redis execution, primary Gazette verification of `Income-tax Act, 2025` (`FY 2026-27`), online dependency CVE scans, and qualified Chartered Accountant sign-off remain pending/BLOCKED**).

## 1. Executive Summary

1. **Zero-float deterministic engine (`backend/financial/`):** Replaced browser-side calculation for authenticated users with pure-`Decimal` statutory computations: slabs, standard deduction, HRA Sec 10(13A) Rule 2A 3-limb minimum, Chapter VI-A caps (`80C`, `80D` self+parents, `80CCD(1B)`, `80TTA/80TTB`, conditional `80CCD(2)`), Sec 87A rebate + marginal relief, surcharge + 25% New Regime cap + surcharge marginal relief, 4% Health & Education Cess, statutory **Sec 288A / 288B ₹10 rounding**, and TDS credits.
2. **Versioned rule registry & honesty gates:** `FY 2025-26` (`active`, Finance Act 2025), `FY 2024-25` (`historical`, Finance (No. 2) Act 2024), and `FY 2026-27` (**`requires_review`**, Income-tax Act 2025 — blocked with HTTP `409` unless explicitly opted in). Unsupported scenarios (capital gains, PGBP, foreign income/DTAA, NRI/RNOR, house property) return `status="unsupported"` with zero silent estimation.
3. **Canonical evidence-grounded profile (`profile.py`):** Reads Phase 2 `ExtractedFinancialFact`, `FactEvidence`, and `ReconciliationFinding`. Materially conflicting facts are preserved explicitly instead of silently overwritten. Raw bank transactions are never auto-promoted to deductions.
4. **Dual-domain public knowledge base (`knowledge.py`, Alembic `0006`):** 18 reviewed entries linking official portals (`incometax.gov.in`, `incometaxindia.gov.in`, `indiacode.nic.in`) with SHA-256 content checksums and metadata filtering (`tax_period`, `legislation`, `verification_status`). Strictly separate from private user documents; `REVOKE ALL` on `tax_calculation_records` from `finmind_agent_ro`.
5. **Backend-integrated UI (`web/`):** Added `web/src/lib/financialApi.ts` and `web/src/components/BackendTaxWorkspace.tsx`, wired into `TaxCaView.tsx` for authenticated users (`!isGuest`) while keeping Guest Demo Mode isolated. Includes formula-safe CSV/JSON audit-pack download (`NOT_AN_OFFICIAL_RETURN`).

## 2. Verification Commands & Actual Results

- `.\venv\Scripts\alembic.exe upgrade head --sql` & `0005_phase2_doc_vault:head --sql` → Exit `0` (`CLEAN_EXIT=0 INCR_EXIT=0`).
- `.\venv\Scripts\python.exe -m pytest tests/test_phase3_tax_engine.py tests/test_phase3_knowledge_eval.py tests/test_phase3_api.py -v -s --tb=short` → Exit `0` (**`106 passed, 1 warning in 5.00s`**).
  - Hand-verified tax scenarios: Sec 288A/288B rounding, FY 2025-26 New & Old slabs/rebates/marginal relief/surcharge caps/cess, FY 2024-25 historical transition, HRA Rule 2A, unsupported/incomplete gates, TDS credits, scenario isolation, CSV formula injection neutralization.
  - Public KB retrieval eval: **`[PHASE3_KB_EVAL] n=52 R@5=1.000 R@1=0.981 MRR=0.987`** (deterministic lexical fallback; live `pgvector` HNSW `BLOCKED` locally).
  -Note: Two initial test-fixture typos in `1.5Cr`/`2Cr` hand-math expectations (`+₹1,040`) and `CurrentUser` mock kwarg (`exp` → `expires_at`) were caught and fixed in the test files; zero bugs found in `calculator.py`.
- `npm --prefix web test -- --run` → Exit `0` (`7/7` test files, `60/60` passed in `24.21s`).
- `npm --prefix web run build` → Exit `0` (`tsc --noEmit` clean; `dist/assets/index-SL1ORLbM.js` `1,039.05 kB` / `293.02 kB` gzip; built in `21.40s`; pre-existing bundle-size warning documented for Phase 8 code-splitting).

## 3. Limitations & Open Blockers (Must Remain Transparent)

- **No qualified CA review:** `professional_ca_review_completed=False` on all rule packages.
- **Offline primary-law blocker:** Verbatim Gazette text and Finance Act, 2026 updates for `Income-tax Act, 2025` (`FY 2026-27`) could not be fetched offline (`kb-ita-2025-draft` and `in-ind-fy2026-27-draft` stay `requires_review`).
- **Live infrastructure blocker:** Local Docker daemon stopped, WSL2 denied, PostgreSQL (`5432`) and Redis (`6379`) closed. Persisted `tax_calculation_records`, live `pgvector` HNSW retrieval, `finmind_agent_ro` role isolation, and pool-reuse verification remain `BLOCKED` locally (CI workflow configured).
- **Production gates unchanged:** `DOCS_REAL_UPLOADS_ENABLED=false`, `DOCUMENT_EXTERNAL_LLM_ENABLED=false`, `DE_EXECUTION_ENABLED=false`.

## 4. Files Created / Modified

- Created: `backend/financial/__init__.py`, `capabilities.py`, `profile.py`, `knowledge.py`, `router.py`, `backend/financial/tax/{__init__,models,registry,calculator,eligibility,comparison,scenarios,reporting}.py`, `backend/financial/tax/versions/{__init__,fy_2024_25,fy_2025_26,fy_2026_27}.py`, `alembic/versions/20261231_1500_0006_phase3_tax_and_knowledge.py`, `web/src/lib/financialApi.ts`, `web/src/components/BackendTaxWorkspace.tsx`, `tests/{test_phase3_tax_engine,test_phase3_knowledge_eval,test_phase3_api}.py`, `docs/DECISIONS/0004-tax-engine-and-knowledge-architecture.md`, `docs/{TAX_ENGINE,FINANCIAL_KNOWLEDGE_BASE}.md`, `docs/phase-reports/phase-03-tax-intelligence.md`.
- Modified: `backend/database.py`, `backend/main.py`, `web/src/components/TaxCaView.tsx`, `docs/{ARCHITECTURE,EVALUATION,IMPLEMENTATION_STATUS,SECURITY,THREAT_MODEL}.md`.

## 5. Next Phase Gate (STOP Before Phase 4)

Do **not** proceed automatically to Phase 4 (Unified AI Agent). Before enabling production agent workflows, run the GitHub Actions PostgreSQL/pgvector/Redis integration suite and verify the restricted non-owner `finmind_agent_ro` role and connection-pool tenant isolation.

**Suggested Git commit message:**
`feat(phase-2.1,3): harden doc intelligence and add deterministic backend tax engine & KB`
