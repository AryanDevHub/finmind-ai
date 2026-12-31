# FinMind AI — Integration Testing Report (Phase 9)

> Last updated: **2026-12-31**
> Infrastructure: Docker Desktop `29.6.2` (`desktop-linux`), PostgreSQL `16.15` (`pgvector 0.8.7`, `finmind-postgres-1`, `127.0.0.1:5432`), Redis `7-alpine` (`finmind-redis-1`, `127.0.0.1:6379`).

## 1. Strict Test Isolation

| Resource | Application Instance (Untouched) | Isolated Test Target |
|---|---|---|
| PostgreSQL DB | `finmind` (`0002_bank_sync_rls` — **untouched**) | `finmind_test` (`0009_phase6_ml_lifecycle`, `33` base tables) |
| Redis DB | `db0` (`keys=2` — **untouched**) | `db15` |
| Volumes / Containers | Preserved (zero deletions) | Reused existing healthy PG/Redis containers |

## 2. Real Alembic Migration Round-Trip (`finmind_test`)

- Executed: `upgrade head` (`0001 → 0009`) → `downgrade 0003_de_metadata` → `upgrade head`.
- Exit codes: **`UP1_EXIT=0 DOWN_EXIT=0 UP2_EXIT=0`**.
- **Real bug discovered & fixed:** `alembic/versions/20261011_0900_0002_bank_sync_and_rls.py` failed on live `downgrade()` with `InvalidTableDefinitionError: cannot drop columns from view` when replacing `agent_transactions`. Fixed via `DROP VIEW IF EXISTS agent_transactions;` + `CREATE VIEW` + re-`GRANT SELECT` to `finmind_agent_ro`.

## 3. Executed Live PG 16 / Redis 7 Integration Suite (**`105 / 105` verified**)

| Test File | Result | Key Coverage |
|---|---|---|
| `tests/test_phase1_1_integration.py` | **`5 / 5` PASSED** | `finmind_agent_ro` isolation, connection-pool GUC cleanup across users/errors, admin demotion, webhooks, `0004` downgrade |
| `tests/test_agent.py` | **`32 / 32` PASSED** | Previously blocked DB-dependent agent SQL/RAG/view tests |
| `tests/test_security.py` | **`17 / 17` PASSED** | Refresh token rotation/reuse family revocation, Redis `bl:*` blacklist, CSRF, cross-tenant API authz |
| `tests/test_bank_sync.py` | **`13 / 13` PASSED** | Setu AA sandbox consent artifacts, HMAC signatures, replay rejection, idempotent sync |
| `tests/test_alerts.py` | **`5 / 5` PASSED** | Redis-backed WebSocket ticket auth (`getdel`), origin checks, live alerts |
| `tests/test_api.py` | **`33 / 33` PASSED** | First run `32/33` (`request_id` anti-enumeration assertion bug fixed) → re-run `1/1` passed |

## 4. Database Role & Least-Privilege Verification

- Role `finmind_agent_ro`: `rolsuper=f`, `rolcanlogin=f`, `rolbypassrls=f`.
- Public base table access: **`0 / 33` tables accessible**.
- `dw` / `analytics_meta` schema table access: **`0` tables accessible**.
- Permitted operations: `SELECT`-only (`INSERT=f`) on `agent_transactions` and `agent_budgets` views.
- RLS status: enabled (`rowsecurity=t`) on `transactions` (`user_isolation_transactions`) and `budgets` (`user_isolation_budgets`). **Known limitation (`SEC-09`):** app role `finmind` is the table owner and is exempt from non-`FORCE` RLS.

## 5. `pgvector` Retrieval & Phase 2–6 Persistence Round-Trip

- Executed inside a rolled-back transaction against live PG 16.15 + `pgvector 0.8.7`: **`PHASE2_TO_6_PERSISTENCE_OK`**.
- Verified cosine similarity ranking (`Grocery Mart=1.0000`, `Coffee Shop=0.0510`) and ORM persistence across `financial_documents`, `tax_calculation_records`, `financial_goals`, `risk_alert_feedback`, and `agent_conversations`.

## 6. Remaining Integration Gaps (`BLOCKED`)

- **Containerized full-stack (`docker build -f Dockerfile.data-engineering`):** `BLOCKED` by host proxy TLS (`x509: certificate signed by unknown authority` fetching `python:3.11-slim`).
- **Live `celery_worker` + `de_worker` Redis-to-PG E2E:** Not run in containerized mode (blocked by TLS build above). Subprocess isolation of `data_engineering/worker.py` IS verified (`0` FastAPI/ML/torch imports).
- **Mature PDF parsers (`pypdf`/`pdfplumber`) & OCR (`pytesseract`/`paddleocr`/`tesseract`):** Not installed locally.
- **Playwright E2E against live FastAPI + PG + Redis:** Not installed locally (Guest Demo Mode was QA'd via built-in webview browser against `vite preview`).
