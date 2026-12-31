# Phase 0 Report — Baseline Audit & Permanent Engineering Contract

- **Date:** 2026-12-31
- **Phase Goal:** Inspect the actual repository, capture honest baseline test/build evidence, reconcile outdated `GEMINI.md` rules with the approved V2 full-stack evolutionary scope, and establish the persistent `docs/` engineering contract. No V2 feature code was implemented.

## 1. Executive Summary

FinMind AI already has a solid full-stack foundation (FastAPI + SQLAlchemy async + pgvector + Redis/Celery + React/TypeScript + LightGBM/ONNX/TreeSHAP + PySpark Medallion ETL). However, inspecting the live code instead of relying on `README.md` uncovered several concrete gaps that must be addressed before building new V2 capabilities:

- **Broken doc link & outdated doc counts:** `docs/MODEL_CARD.md` did not exist (`docs/` folder was missing entirely), and Vitest runs `54` tests (not `53`).
- **Missing RBAC (`SEC-01`, High):** All `/api/data-engineering/*` endpoints (including job triggers and global warehouse reads) accept any authenticated user; `User` has no `role` / `is_admin` column.
- **Client-side-only Tax/CA & Vault (`SEC-02`, High):** `docVault.ts`, `taxEngine.ts`, and `caAdvisor.ts` operate solely in browser `localStorage` under a single global key (`finmind_doc_vault_v1`) and auto-seed sample Form 16/AIS/receipt documents.
- **Encryption key coupling (`SEC-03`, Medium):** `backend/encryption.py` derives its AES-256-GCM DEK from `SECRET_KEY` (JWT signing key) with no key-version prefix.
- **Webhook replay fail-open (`SEC-04`, Medium):** `_event_too_old()` returns `False` when timestamps are absent or unparseable.
- **ML benchmark anomaly:** All three LightGBM rows in `ml_models/benchmarks/ieee_cis_metrics.json` report `"best_iteration": 1`, indicating early stopping terminated after one boosting round.
- **Frontend bundle size:** Vite reports `dist/assets/index-BccgzWyN.js` = `995.33 kB` (`282.30 kB` gzip) — over the 900 kB warning threshold.

## 2. Files Created and Modified

**Modified:**
- `GEMINI.md` — Reconciled outdated frontend-only restrictions with approved V2 evolutionary scope and aligned design tokens with shipped `web/src/index.css`.

**Created:**
- `docs/DECISIONS/0001-v2-engineering-contract-and-scope-reconciliation.md`
- `docs/V2_ROADMAP.md`
- `docs/ARCHITECTURE.md`
- `docs/IMPLEMENTATION_STATUS.md`
- `docs/SECURITY.md`
- `docs/THREAT_MODEL.md`
- `docs/EVALUATION.md`
- `docs/MODEL_CARD.md`
- `docs/DATA_CARD.md`
- `docs/DEPLOYMENT.md`
- `docs/phase-reports/phase-00-baseline-and-contract.md`

## 3. Architecture Decisions and Rationale

- Documented in [ADR-0001](../DECISIONS/0001-v2-engineering-contract-and-scope-reconciliation.md).
- Kept legacy Streamlit (`frontend/`, `Dockerfile.frontend`) frozen by default to avoid splitting effort.
- Reconciled `GEMINI.md` design tokens to match the shipped dual light/dark theme in `web/src/index.css` rather than forcing conflicting dark-only hex codes.

## 4. Actual Test Commands and Results

| Command | Exit | Result | Notes |
|---|---|---|---|
| `python -m pytest ...` (system Python) | `1` | Failed: `No module named pytest` | System `C:\Python313\python.exe` lacks venv deps; switched to `.\venv\Scripts\python.exe` |
| `.\venv\Scripts\python.exe -m pytest tests/test_sql_guard.py tests/test_analytics.py tests/test_alerts.py tests/test_de_api.py -q --tb=short` | `1` | **`63 passed, 5 errors`** (`34.05s`) | All 5 errors are `ConnectionRefusedError [WinError 1225]` connecting to Postgres (`tests/conftest.py:49`); standalone unit tests passed |
| `.\venv\Scripts\python.exe -m pytest data_engineering/tests -q --tb=short` | `0` | **`10 passed`** (`356.46s`) | Full local PySpark Medallion, quality, incremental & DW test suite passed |
| `npm --prefix web test -- --run` | `0` | **`6/6 files, 54/54 tests passed`** (`33.20s`) | Minor React act/reduced-motion stderr notices only |
| `npm --prefix web run build` | `0` | **PASS** (`24.49s`) | `tsc --noEmit` clean; Vite chunk warning (`995.33 kB` main JS) |

**Not executed in Phase 0:**
- DB/Redis-dependent integration tests (`test_api.py`, `test_security.py`, `test_bank_sync.py`, `test_agent.py`, velocity/alert DB fixtures) — local Postgres & Redis are not running in this environment.
- Docker Compose image builds and container runtime checks.
- Live Groq LLM calls or Setu AA sandbox API calls.

## 5. Measured Performance (Baseline Artifacts)

- **Model-level fraud inference (`ml_models/model_metrics.json`, 1-thread):** ONNX `0.009 ms` p50 (`0.013 ms` p99); TreeSHAP `1.143 ms` p50 (`1.275 ms` p99).
- **Local DE batch (`batch_20261206T074527Z_a3d88599`):** `100,500` rows in `128.452 s` (`99,501` valid, `499` quarantined, `500` dupes, `99.5%` quality).
- **Frontend production bundle:** `index-BccgzWyN.js` `995.33 kB` (`282.30 kB` gzip), `index-Be4Lu9kT.css` `62.78 kB` (`12.49 kB` gzip).

## 6. Security Review

- Full findings logged in [docs/SECURITY.md](../SECURITY.md) (`SEC-01` through `SEC-10`) and [docs/THREAT_MODEL.md](../THREAT_MODEL.md).
- Highest priority open risks: `SEC-01` (no admin RBAC on DE routes) and `SEC-02` (global unencrypted `localStorage` Document Vault with auto-seeded sample docs).
- No secrets, credentials, or application code were modified in Phase 0.

## 7. Known Limitations

- Local Postgres and Redis were unavailable during Phase 0; full backend integration tests must be run via Docker Compose or CI.
- In-app fraud model is trained on simulated data; IEEE-CIS benchmark needs investigation for `best_iteration: 1`.
- Tax/CA and Document Vault are currently browser-only prototypes.

## 8. Manual Verification Instructions

1. Review `GEMINI.md` and `docs/DECISIONS/0001-v2-engineering-contract-and-scope-reconciliation.md` to confirm V2 scope and design tokens.
2. Review `docs/SECURITY.md` (`SEC-01`–`SEC-10`) and `docs/V2_ROADMAP.md` phasing.
3. Confirm `docs/MODEL_CARD.md` link from `README.md` resolves cleanly.
4. Optionally run `docker compose up -d postgres redis` and execute `.\venv\Scripts\python.exe -m pytest -v --tb=short` to capture the full DB-backed backend baseline.

## 9. Suggested Git Commit Message

`docs: establish V2 engineering contract, ADR-0001, and baseline audit docs`

## 10. GO / NO-GO Recommendation for Next Phase

**GO for Phase 1 (Security, Authz, Isolation & Demo Hygiene)** — once the owner approves starting Phase 1. Phase 0 changed only governance/documentation files, baseline standalone tests and web build are green, and the highest-severity gaps (`SEC-01`, `SEC-02`, `SEC-03`, `SEC-04`) are clearly scoped and ready for incremental remediation.
