# Phase 9 Report — Integrated Evaluation, Observability, Security & Live PG/Redis Verification

- **Date:** 2026-12-31
- **Status:** **`CONDITIONAL PASS`** — **PostgreSQL 16.15 + `pgvector 0.8.7` + Redis 7 live integration is NOW `INTEGRATION_VERIFIED`!**
  - **`105 / 105` live PG/Redis integration tests verified** (`104/105` first run + `1/1` after fixing `test_api.py` `request_id` assertion — incl. **`5/5` `test_phase1_1_integration.py`**, **`17/17` `test_security.py`**, **`32/32` `test_agent.py`**, **`13/13` `test_bank_sync.py`**, **`5/5` `test_alerts.py`**, **`33/33` `test_api.py`**).
  - **`277 / 277` backend unit tests** (`273` Phases 1–7 + `4` Phase 9 release checks) + **`65 / 65` Vitest tests** + **`tsc --noEmit && vite build`** clean.
  - Remaining blockers: **`docker build` host-proxy TLS (`x509: certificate signed by unknown authority`)**, **`GROQ_API_KEY` unset**, **mature PDF/OCR wheels**, **Playwright/axe/Lighthouse**, and **`pip-audit`**.
- **Next Phase:** Phase 10 — Deployment and Professional Portfolio Release (NOT started; stop here)

---

## 1. Real Bugs Caught & Fixed During Phase 9

1. **`de_worker` import-time crash (`backend/tasks.py`):** AST audit found top-level imports of `ml_models` (`lightgbm`/`onnxruntime`), `backend.alerts` (`fastapi`), and `backend.embeddings` (`sentence_transformers`/`torch`). Fixed by creating standalone [data_engineering/worker.py](../../data_engineering/worker.py) (`de_celery_app` on queue `data_engineering`), updating [docker-compose.yml](../../docker-compose.yml), and removing `COPY backend/` from [Dockerfile.data-engineering](../../Dockerfile.data-engineering). Verified by isolated subprocess import test (`0` forbidden modules loaded).
2. **Real PostgreSQL migration downgrade bug (`0002_bank_sync_and_rls.py`):** Caught immediately by live `downgrade("base")`: PostgreSQL forbids dropping the `source` column via `CREATE OR REPLACE VIEW agent_transactions` (`InvalidTableDefinitionError`). Fixed with `DROP VIEW IF EXISTS agent_transactions;` + `CREATE VIEW` + re-`GRANT SELECT` to `finmind_agent_ro`.
3. **Stale anti-enumeration test assertion (`tests/test_api.py:48`):** Phase 1 added unique `request_id` per response, causing exact dict equality to fail on two identical `401` payloads. Updated to assert both return `401`, non-empty `request_id`, and identical payloads excluding `request_id`.

---

## 2. Live Infrastructure Verified (Non-Destructive)

| Target | Result | Safety Verification |
|---|---|---|
| Docker Desktop `29.6.2` (`desktop-linux`) | `READY` | Zero existing containers/volumes deleted |
| `finmind-postgres-1` (`pgvector/pgvector:pg16`) | `HEALTHY` (`127.0.0.1:5432`) | App DB `finmind` confirmed **untouched** at `0002_bank_sync_rls` |
| `finmind-redis-1` (`redis:7-alpine`) | `HEALTHY` (`127.0.0.1:6379`) | App Redis **`db0` (`keys=2`) untouched**; tests isolated to **`db15`** |
| Isolated `finmind_test` migrations | `UP1=0, DOWN=0, UP2=0` | `0001 → 0009` → `downgrade 0003` → `upgrade head`; `pgvector 0.8.7`; `33` public base tables |
| `finmind_agent_ro` least-privilege audit | **`0 / 33` tables accessible** | `rolsuper=f`, `rolcanlogin=f`, `rolbypassrls=f`; **`0` `dw`/`analytics_meta` tables**; only `SELECT` (`INSERT=f`) on `agent_transactions` & `agent_budgets` views |
| RLS policies | `ACTIVE` | `transactions` (`user_isolation_transactions`), `budgets` (`user_isolation_budgets`); `rowsecurity=t` (note: app role `finmind` is table owner — non-`FORCE` RLS protects `finmind_agent_ro`, not owner!) |
| `pgvector` cosine retrieval & Phase 2–6 persistence | **`PHASE2_TO_6_PERSISTENCE_OK`** | Rolled-back round-trip across `transactions` (`Grocery Mart=1.0000`, `Coffee Shop=0.0510`), `financial_documents`, `tax_calculation_records`, `financial_goals`, `risk_alert_feedback`, `agent_conversations` |

---

## 3. Actual Executed Test Suites & Exit Codes

| Command / Suite | Exit | Result |
|---|---|---|
| Live Alembic `0001→0009` → `downgrade 0003` → `upgrade head` (`finmind_test`) | `0` | `UP1_EXIT=0 DOWN_EXIT=0 UP2_EXIT=0` |
| Live PG/Redis suite (`test_phase1_1_integration.py`, `test_security.py`, `test_api.py`, `test_agent.py`, `test_bank_sync.py`, `test_alerts.py`) | `1 → 0` | First run `104 passed, 1 failed` (`test_api.py:48` `request_id`); after fix **`1 passed in 11.02s`** → **`105 / 105` verified!** |
| `tests/test_phase1_1_integration.py` (incl. `finmind_agent_ro`, pool hygiene, admin demotion, webhooks, `0004` downgrade) | `0` | **`5 / 5` PASSED** |
| `tests/test_agent.py` (previously 32 DB-blocked tests) | `0` | **`32 / 32` PASSED** |
| `tests/test_security.py` / `test_bank_sync.py` / `test_alerts.py` | `0` | **`17/17` / `13/13` / `5/5` PASSED** |
| Backend unit regression (15 files) + `tests/test_phase9_release_checks.py` | `0` | **`273/273` + `4/4` = `277` PASSED** |
| Active fraud model SHA-256 + strict `FraudScorer` load | `0` | `a5c138cbc1af`, `5/5` checksums, `auto_block_enabled=False` |
| `run_live_eval.py --provider groq` / `--provider none` | `2` / `0` | `GROQ_API_KEY` unset (`BLOCKED`); dry run **`40/80 (0.500)`** |
| `npm --prefix web test -- --run` & `npm --prefix web run build` | `0` | **`65/65` Vitest**; `vite build` clean (`156.00 kB / 46.09 kB gzip`, **0 warnings**) |
| `docker build -f Dockerfile.data-engineering -t finmind-data-engineering:phase9-check .` | `1` | **`BLOCKED`:** host proxy TLS (`x509: certificate signed by unknown authority` fetching `python:3.11-slim` token) |

---

## 4. Release Safety Gates & Profiles

All 4 default gates remain **`False`**: `AGENT_V2_PRIVATE_DATA_ENABLED`, `DOCS_REAL_UPLOADS_ENABLED`, `DOCUMENT_EXTERNAL_LLM_ENABLED`, `DE_EXECUTION_ENABLED`.

- **Profile A — Public Synthetic Portfolio Demo:** **`CONDITIONAL GO`** (run Playwright visual QA once browser tooling is available).
- **Profile B — Local Developer Integration Env:** **`INTEGRATION_VERIFIED` (PG 16 + pgvector 0.8.7 + Redis 7 live!)**; container builds require resolving the host proxy CA cert for Docker Hub.
- **Profile C — Authenticated Private-Data Production App:** **`NO-GO`** pending `GROQ_API_KEY` live 80-prompt holdout, mature PDF/OCR wheels, containerized `de_worker` E2E, Playwright/axe/Lighthouse QA, online CVE scans (`pip-audit`/`npm audit`), and qualified CA review (`FY 2026-27`).

---

## 5. Files Created & Modified (Phase 9)
- **Created:** [data_engineering/worker.py](../../data_engineering/worker.py), [tests/test_phase9_release_checks.py](../../tests/test_phase9_release_checks.py).
- **Modified:** [alembic/versions/20261011_0900_0002_bank_sync_and_rls.py](../../alembic/versions/20261011_0900_0002_bank_sync_and_rls.py), [tests/test_api.py](../../tests/test_api.py), [docker-compose.yml](../../docker-compose.yml), [Dockerfile.data-engineering](../../Dockerfile.data-engineering), [docs/IMPLEMENTATION_STATUS.md](../IMPLEMENTATION_STATUS.md), [docs/EVALUATION.md](../EVALUATION.md), [docs/DEPLOYMENT.md](../DEPLOYMENT.md), [docs/SECURITY.md](../SECURITY.md), and this report.

---

## 6. Suggested Git Commit Message

```text
fix(integration): verify live PG16+pgvector+Redis15 (105/105), fix 0002 downgrade & isolate de_worker

- Fix 0002_bank_sync_and_rls downgrade (DROP VIEW + CREATE VIEW instead of CREATE OR REPLACE VIEW)
- Isolate data_engineering/worker.py from backend.tasks (avoids ml_models/fastapi/torch import crash)
- Update test_api.py anti-enumeration assertion to ignore unique per-request request_id
- Live-verify migrations 0001-0009, 0/33 table grants to finmind_agent_ro, 32/32 test_agent.py, 5/5 phase1_1_integration
- Keep all 4 production safety gates False; document host-proxy TLS blocker on docker build
```

**Overall Phase 9 Verdict: `CONDITIONAL PASS` — GO for Phase 10 (Deployment & Portfolio Release packaging) when explicitly requested.**
