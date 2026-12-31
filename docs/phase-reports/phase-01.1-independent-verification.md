# Phase 1.1 Report — Independent Security Verification, Runtime Validation & Roadmap Reconciliation

- **Date:** 2026-12-31
- **Verdict:** **CONDITIONAL PASS** (code defects discovered during independent review were fixed and unit-tested; live PostgreSQL/pgvector/Redis integration checks and online dependency CVE scans remain **BLOCKED** locally due to missing Docker daemon / DB services / network access, and are wired into GitHub Actions CI for execution).
- **No Phase 2+ feature work was started.**

## 1. Executive Summary & Authoritative Roadmap Reconciliation

- Restored the **exact approved Phase 0–10 sequence** across [V2_ROADMAP.md](../V2_ROADMAP.md), [IMPLEMENTATION_STATUS.md](../IMPLEMENTATION_STATUS.md), [SECURITY.md](../SECURITY.md), [THREAT_MODEL.md](../THREAT_MODEL.md), [EVALUATION.md](../EVALUATION.md), and [DEPLOYMENT.md](../DEPLOYMENT.md):
  - Phase 0 → Phase 1 → Phase 1.1 → **Phase 2 (Intelligent Document Processing & Financial Evidence Vault)** → Phase 3 (Versioned KB & Deterministic Tax Engine) → Phase 4 (Unified AI Agent) → Phase 5 (Planning & Proactive Intelligence) → Phase 6 (Fraud & ML) → Phase 7 (DE & Warehouse Reliability) → Phase 8 (Product Design & UX) → Phase 9 (Eval, Observability & Reliability) → Phase 10 (Deployment & Portfolio Release).

## 2. Independent Phase 1 Code Review — Confirmed Gaps Found & Fixed

Reviewing the full 23-file Git diff surfaced **5 real defects**, all fixed in Phase 1.1:

1. **Encryption did NOT fail closed in production (`backend/settings.py`, `backend/encryption.py`):** Previously `_active_key()` only logged a warning and fell back to `SECRET_KEY`. **Fixed:** `Settings._prod_checks()` and `_active_key()` now raise `ValueError`/`RuntimeError` in `prod` if `ENCRYPTION_KEY` is missing or equals `SECRET_KEY`; unknown `kid` fails safely (`ValueError`).
2. **Stale TanStack Query cache on direct account switch (`web/src/lib/auth.tsx`):** `login()` did not call `qc.clear()`. **Fixed:** `qc.clear()` now executes on `login()` alongside `loginAsGuest()`, `logout()`, and `onSessionExpired()`.
3. **`retry_batch` checked DB before execution boundary (`backend/de_router.py`):** Moved `_ensure_de_execution_available()` first so disabled deployments consistently return `503` without probing Postgres.
4. **DE dashboard conflated `401` and `403` (`web/src/components/DataEngineeringDashboard.tsx`):** Split into explicit `401` (`Authentication Required`) and `403` (`Administrator Privileges Required`) states, and added an explicit temporary boundary banner noting `DE_EXECUTION_ENABLED=false` (full Spark boundary repair scheduled for Phase 7).
5. **Authenticated real file uploads still enabled in browser `localStorage` (`web/src/components/TaxCaView.tsx`):** Disabled real file uploads and text-paste storage for authenticated users (`!isGuest`) and classified `localStorage` explicitly as an interim local prototype pending Phase 2 encrypted server storage. Preserved clearly labelled synthetic demo documents in Guest Demo Mode, manual calculator inputs, and explicit legacy `v1` **Export JSON / Delete Legacy Data** controls.

Also corrected inaccurate documentation wording:
- `audit_logs` is **application-level append-only only** (not DB-role tamper-proof while the app connects as table owner).

## 3. Infrastructure Audit (Windows)

| Check | Actual Result |
|---|---|
| Docker CLI | Installed (`29.6.2`) |
| Docker Daemon | **NOT running** (`open //./pipe/docker_engine: The system cannot find the file specified.`) |
| WSL2 | `Wsl/E_ACCESSDENIED` inside sandbox |
| PostgreSQL (`127.0.0.1:5432`) | `TcpTestSucceeded: False` |
| Redis (`127.0.0.1:6379`) | `TcpTestSucceeded: False` |
| `pip-audit` | Not installed in `venv` |
| `npm audit --omit=dev` | `403 Forbidden` (offline sandbox policy) |

Because live infrastructure is unavailable locally, **no integration test is claimed as passing**. Instead:
- Created real, unmocked Postgres/pgvector + Redis integration tests in [tests/test_phase1_1_integration.py](../../tests/test_phase1_1_integration.py) covering:
  - `finmind_agent_ro` role attributes (`rolsuper=false`, `rolcanlogin=false`, `rolbypassrls=false`, `rolcreaterole=false`, `rolcreatedb=false`), unauthorized table/DDL/DML denials, and tenant scoping.
  - Connection-pool reuse across `alice` → exception → `plain` session → `bob`.
  - Two-user (`alice`, `bob`) + admin matrix: bank connection IDOR, registration self-elevation blocked, non-admin `403` with zero Celery dispatches, admin `200`, immediate `403` after DB demotion even with stale admin JWT.
  - Live webhook stale/malformed timestamp rejection.
  - Real Postgres Alembic downgrade (`0004` → `0003`) and re-upgrade (`0003` → `0004`).
- Updated [.github/workflows/ci.yml](../../.github/workflows/ci.yml) to run `alembic upgrade head && alembic downgrade 0003_de_metadata && alembic upgrade head`, full `pytest -v --tb=short`, `pip-audit`, and `npm audit --omit=dev`.

## 4. Actual Test Commands and Results

| Command | Exit | Result | Tier |
|---|---|---|---|
| `.\venv\Scripts\python.exe -m pytest tests/test_phase1_security.py tests/test_de_api.py tests/test_sql_guard.py -v --tb=short` (initial Phase 1.1 run) | `1` | `64 passed, 1 failed` (`test_de_validation_and_error_handling` expected `404` before `503` after reordering `retry_batch`) | `UNIT_TESTED` |
| `.\venv\Scripts\python.exe -m pytest tests/test_phase1_security.py tests/test_de_api.py tests/test_sql_guard.py -v --tb=short` (after test patch) | `0` | **`65 passed` (`17.95s`)** | `UNIT_TESTED` |
| `npm --prefix web test -- --run` | `0` | **`7/7 files, 60/60 tests passed` (`25.88s`)** | `UNIT_TESTED` |
| `npm --prefix web run build` | `0` | **PASS (`20.38s`)**, `tsc --noEmit` clean; `index-BpN9m0Hx.js` `1,003.70 kB` (`284.69 kB` gzip) | `UNIT_TESTED` |
| `.\venv\Scripts\python.exe -m pip show pip-audit` | `1` | Not installed | `BLOCKED` |
| `npm --prefix web audit --omit=dev` | `1` | `403 Forbidden` (offline sandbox) | `BLOCKED` |
| `tests/test_phase1_1_integration.py` / `test_security.py` / `test_api.py` / `test_bank_sync.py` / `test_agent.py` | Not run | Local Postgres/Redis unavailable | `BLOCKED` |
| `data_engineering/tests` | Not re-run | No DE core logic changed (`10/10` passed in Phase 0, `356.46s`) | Previous `RUNTIME_VERIFIED` |

## 5. Dependency Findings

- Frontend uses `web/package-lock.json` (`npm ci`).
- Python uses loose `>=` ranges in `requirements-backend.txt` / `requirements-dev.txt` (no hash-pinned lockfile yet — Phase 10).
- Local `venv` (`pip list --format=freeze`) contains leftover legacy packages not referenced in `requirements-backend.txt`: `python-jose==3.5.0`, `ecdsa==0.19.2`, `rsa==4.9.1`, `urllib3==1.26.20`, `chromadb==0.5.23`, `passlib==1.7.4`. Do not upgrade/remove blindly without running full CI.
- Existing Vite bundle-size warning (`1,003.70 kB`) documented and queued for Phase 8.

## 6. Unresolved Blockers & Risks

1. **Live Postgres/pgvector + Redis integration tests NOT executed locally** (`SEC-01`, `SEC-04`, SQL agent role & pool reuse, Alembic `0004` live `upgrade`/`downgrade`, refresh-token replay, WebSocket cross-user isolation).
2. **Online CVE scans (`pip-audit`, `npm audit`) NOT executed** (`SEC-11`).
3. **`audit_logs` & `transactions`/`budgets` RLS run under table-owner role** (`SEC-09`, `SEC-10`) — non-owner runtime DB role & DB-enforced immutability queued for Phase 9.
4. **DE execution boundary (`DE_EXECUTION_ENABLED=false`) is a temporary mitigation** — permanent Spark isolation/boundary redesign queued for Phase 7.
5. **Document Vault remains an interim local prototype** (real authenticated uploads disabled) until **Phase 2**.

## 7. Files Created / Modified in Phase 1.1

**Created:**
- `tests/test_phase1_1_integration.py`
- `docs/phase-reports/phase-01.1-independent-verification.md`

**Modified:**
- `backend/settings.py`, `backend/encryption.py`, `backend/de_router.py`
- `web/src/lib/auth.tsx`, `web/src/components/DataEngineeringDashboard.tsx`, `web/src/components/TaxCaView.tsx`
- `tests/test_de_api.py`, `tests/test_phase1_security.py`
- `.github/workflows/ci.yml`
- `docs/V2_ROADMAP.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/SECURITY.md`, `docs/THREAT_MODEL.md`, `docs/EVALUATION.md`, `docs/DEPLOYMENT.md`

## 8. Suggested Git Commit Message

`fix(security): Phase 1.1 fail-closed prod encryption, cache clear, vault gate, CI PG tests & roadmap fix`

## 9. Final Decision & GO / NO-GO

- **Phase 1.1 Verification Result:** **CONDITIONAL PASS** (all offline-verifiable code defects fixed and unit-tested; live DB/Redis & CVE blockers explicitly tracked with reproducible CI workflow).
- **Release Gate (Production):** **NO-GO** until GitHub Actions CI (or local Docker Compose) executes `alembic upgrade/downgrade/upgrade`, full `pytest -v` (incl. `test_phase1_1_integration.py`), and online `pip-audit` / `npm audit`.
- **Next Feature Phase:** **GO for Phase 2 (Intelligent Document Processing and Financial Evidence Vault)** once approved, keeping real document uploads disabled in the UI until Phase 2 backend encrypted storage is complete. I have stopped here and will not start Phase 2 automatically.
