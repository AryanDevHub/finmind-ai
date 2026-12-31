# Phase 1 Report — Security, Correctness & Architectural Repairs

- **Date:** 2026-12-31
- **Phase Goal:** Close high-severity authorization/isolation gaps, remove hardcoded financial values and fabricated audit/tool traces, add key separation, CSRF, security headers, structured redacting logging, request IDs, append-only audit logs, clean/incremental Alembic migration `0004`, and resolve the operational backend vs Data Engineering packaging boundary.

## 1. Executive Summary

Phase 1 hardened FinMind AI across backend security, frontend financial truthfulness, and deployment boundaries without rewriting existing working subsystems:

- **Financial correctness & zero fabrication:** Eliminated all hardcoded defaults (`₹18.4L`, `₹1.96L`, `₹96k`, `₹25k`, `₹288k`, `₹30,650`), fabricated Form 16/AIS match and HDFC ERGO strings, and fabricated `run_sql_query` / `semantic_search_transactions` tool traces from `taxEngine.ts`, `docVault.ts`, and `caAdvisor.ts`. Missing facts stay explicitly `null` (`unknown`).
- **Strict demo isolation & explicit legacy migration:** Scoped browser Document Vault storage to `finmind_doc_vault_v2:guest` vs `user:<id>`, prohibited auto-seeding sample docs for authenticated accounts, removed hardcoded real-login credentials from `AuthScreen.tsx`, and added explicit **Export JSON / Import Non-Demo Docs / Delete Legacy Data** actions for legacy `finmind_doc_vault_v1` data.
- **RBAC & tenant isolation:** Added `users.role` (`user`/`admin`) + `audit_logs` via Alembic `0004_phase1_rbac_audit`, switched all 12 `/api/data-engineering/*` endpoints to `require_admin` (authoritative fresh DB lookup so demotions override stale JWTs), and added explicit GUC/ROLE reset in `agent_readonly_session`.
- **Security hardening:** Decoupled versioned AES-256-GCM encryption (`ENCRYPTION_KEY`, `v2:<kid>:`, rotation + legacy `v1` decrypt), CSRF Origin validation on `/auth/refresh` and `/auth/logout`, WebSocket Origin check, SSRF guard on `AA_BASE_URL`, fail-closed `prod` webhook replay protection, fail-closed DE rate limiter, secret/PII redaction in logs and task errors, standardized JSON error envelope + `X-Request-ID`, FastAPI security headers, and fixed `web/nginx.conf` header inheritance.
- **Packaging boundary:** Introduced `DE_EXECUTION_ENABLED` (`false` in lean `docker-compose.yml` backend/worker images) so lean deployments fail explicitly with `503` instead of accepting `202` jobs that crash with `ModuleNotFoundError: data_engineering`.

## 2. Files Created and Modified

**Created:**
- `docs/DECISIONS/0002-phase-1-security-correctness-and-boundaries.md`
- `backend/logging_util.py`
- `backend/money.py`
- `backend/audit.py`
- `alembic/versions/20261231_0900_0004_phase1_rbac_and_audit.py`
- `web/src/lib/money.ts`
- `web/src/lib/taxHelpers.ts`
- `tests/test_phase1_security.py`
- `web/src/test/phase1FinancialCorrectness.test.ts`
- `docs/phase-reports/phase-01-security-correctness.md`

**Modified:**
- `backend/settings.py`, `backend/encryption.py`, `backend/database.py`, `backend/schemas.py`, `backend/auth.py`, `backend/de_router.py`, `backend/main.py`, `backend/tasks.py`
- `web/src/lib/docVault.ts`, `web/src/lib/taxEngine.ts`, `web/src/lib/caAdvisor.ts`, `web/src/lib/demoData.ts`
- `web/src/types/index.ts`, `web/src/App.tsx`, `web/src/components/TaxCaView.tsx`, `web/src/components/AIChatDrawer.tsx`, `web/src/components/AuthScreen.tsx`
- `web/nginx.conf`, `docker-compose.yml`, `.env.example`
- `tests/test_de_api.py`, `web/src/test/components.test.tsx`
- `docs/SECURITY.md`, `docs/IMPLEMENTATION_STATUS.md`

## 3. Architecture Decisions and Rationale

See [ADR-0002](../DECISIONS/0002-phase-1-security-correctness-and-boundaries.md). Highlights:
- Authoritative DB lookup in `require_admin` keeps normal endpoints fast while making admin revocations immediate.
- Versioned `v2:<kid>:` encryption preserves full backward compatibility with legacy `v1` ciphertexts derived from `SECRET_KEY`.
- Explicit `DE_EXECUTION_ENABLED=false` boundary prevents broken lazy imports in lean Docker images without bloating FastAPI with Spark/JVM.
- Replaced weakened `assert "pyspark" not in sys.modules or True` in `tests/test_de_api.py` with a real subprocess import check.

## 4. Actual Test Commands and Results

| Command | Exit | Result |
|---|---|---|
| `.\venv\Scripts\python.exe -m pytest tests/test_phase1_security.py tests/test_de_api.py tests/test_sql_guard.py -v --tb=short` | `0` | **`65 passed`** (`24.95s`) |
| `.\venv\Scripts\alembic.exe upgrade head --sql` | `0` | **PASS** (`0001` → `0004_phase1_rbac_audit` clean DDL generated) |
| `.\venv\Scripts\alembic.exe upgrade 0003_de_metadata:head --sql` | `0` | **PASS** (after fixing doubled `ck_` constraint prefix → `ck_users_role_valid`, `ck_audit_logs_audit_outcome_valid`) |
| `npm --prefix web test -- --run` | `0` | **`7/7 files, 60/60 tests passed`** (`24.37s`) |
| `npm --prefix web run build` | `0` | **PASS** (`26.41s`, `tsc --noEmit` clean; Vite chunk `1,002.51 kB` / `284.46 kB` gzip) |

**Not executed in Phase 1 (blocked by environment):**
- Live PostgreSQL/Redis integration tests (`test_api.py`, `test_security.py`, `test_bank_sync.py`, `test_agent.py`, live two-user DB IDOR & connection-pool tests, live `alembic upgrade head`) — local Postgres/Redis are not running in this environment.
- Dependency vulnerability network scans (`pip-audit` / `npm audit`) — sandbox has no network access; run in CI or online terminal.
- Full dependency lockfile generation (requires network resolution to lock transitive hashes; `web/package-lock.json` is already committed).
- Docker image builds & container runtime checks.

## 5. Measured Performance

- Backend unit/security/DE/SQL-Guard suite: `65` tests in `24.95s`.
- Frontend Vitest suite: `60` tests in `24.37s`.
- Frontend production build: `index-B2lSyjlO.js` `1,002.51 kB` (`284.46 kB` gzip), `index-DENh5X2s.css` `62.95 kB` (`12.49 kB` gzip).

## 6. Security Review

- Resolved/mitigated: `SEC-01`, `SEC-02` (browser isolation; server encryption in Phase 3), `SEC-03`, `SEC-04`, `SEC-06`, `SEC-10`; partially mitigated `SEC-05` and `SEC-08`.
- Fixed nginx child-location `add_header` override bug and added `server_tokens off;`.
- Remaining open items documented honestly in [SECURITY.md](../SECURITY.md): `SEC-07` (server-side Document Vault upload hardening — Phase 3/5), `SEC-09` (non-owner runtime DB role verification — Phase 8), online CVE scans (`pip-audit`/`npm audit`), and live two-user Postgres/Redis integration test execution.

## 7. Known Limitations

- Local Postgres/Redis unavailable → live DB migration execution and two-user Postgres IDOR/connection-pool tests must be run with Postgres/Redis up (CI or Docker).
- Tax/CA and Document Vault are now honest, isolated, and non-fabricating, but remain browser-local until Phase 2 (backend `Decimal` tax engine) and Phase 3 (encrypted server Document Vault).
- Vite main chunk remains >900 kB (`1,002.51 kB`); code-splitting is queued for Phase 8.
- Transitive Python dependency hash lockfile (`pip-compile` / `uv.lock`) not generated offline.

## 8. Manual Verification Instructions

1. Run `.\venv\Scripts\python.exe -m pytest tests/test_phase1_security.py tests/test_de_api.py tests/test_sql_guard.py -v`
2. Run `npm --prefix web test -- --run` and `npm --prefix web run build`
3. Start Postgres + Redis (`docker compose up -d postgres redis`), run `.\venv\Scripts\alembic.exe upgrade head`, then run the full suite `.\venv\Scripts\python.exe -m pytest -v --tb=short` (including `test_api.py`, `test_security.py`, `test_bank_sync.py`, `test_agent.py`).
4. In an online shell, run `pip-audit` (or `safety`) and `npm --prefix web audit`.
5. Sign in to the UI as a normal user and verify Data Ops returns `403` admin-required; open AI CA & Tax and verify no fake ₹18.4L salary or fake TDS match appears.

## 9. Suggested Git Commit Message

`feat(security): Phase 1 RBAC, audit logs, versioned encryption, CSRF, honest Tax/CA & DE boundary`

## 10. GO / NO-GO Recommendation for Next Phase

**CONDITIONAL GO for Phase 2 (Deterministic Backend Tax Engine)** — all offline unit/security/UI/build/DDL checks pass and critical fabrication/RBAC/isolation defects are fixed. Before production release, execute live Postgres/Redis migrations + full CI pytest + online CVE scans (`pip-audit` / `npm audit`). I have stopped here and will not start Phase 2 automatically.
