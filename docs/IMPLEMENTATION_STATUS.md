# FinMind AI — Implementation Status Tracker

> **Taxonomy:** `NOT_STARTED` | `IN_PROGRESS` | `IMPLEMENTED` | `TESTED` | `RUNTIME_VERIFIED` | `DEPLOYED` | `BLOCKED`
> **Verification Detail (Phase 1.1):** Distinguishes `IMPLEMENTED` vs `UNIT_TESTED` vs `INTEGRATION_VERIFIED` vs `RUNTIME_VERIFIED` vs `BLOCKED`.
>
> Last independently reviewed: **2026-12-31 (Phase 9)**

## 1. Core Platform & Phase 1 / 1.1 Verification Matrix

| Feature / Subsystem | Status | Verification Tier | Evidence / Notes |
|---|---|---|---|
| Auth (JWT, rotating refresh cookie, bcrypt, Redis blacklist fail-closed) | `IMPLEMENTED` | `UNIT_TESTED` / DB `BLOCKED` | CSRF & stale-admin-JWT unit-tested; live DB/Redis tests (`test_security.py`) blocked locally (no Docker/PG/Redis) |
| Query cache isolation (`qc.clear()` in `login`, `loginAsGuest`, `logout`, expiry) | `TESTED` | `UNIT_TESTED` | **Phase 1.1 fix:** added `qc.clear()` to `login()` in `web/src/lib/auth.tsx` |
| Transactions & budgets CRUD (`NUMERIC(14,2)`, app-layer `WHERE user_id = ...`) | `IMPLEMENTED` | `BLOCKED` (DB Integration) | Source verified; live two-user DB matrix in `test_security.py` & `test_phase1_1_integration.py` |
| Real-time fraud scoring (LightGBM → ONNX + isotonic + TreeSHAP) | `IMPLEMENTED` | `UNIT_TESTED` (Artifact) | Simulated data (`a5c138cbc1af`); IEEE-CIS has `best_iteration=1` (**Phase 6**) |
| Live risk preview & UPI Shield modal (simulated) | `TESTED` | `UNIT_TESTED` | Covered by Vitest |
| Velocity windows & WebSocket live alerts (`Origin` check + ticket auth) | `IMPLEMENTED` | `BLOCKED` (Redis) | Live Redis/socket tests blocked locally |
| RBI AA bank sync (Setu sandbox, HMAC, SSRF guard, fail-closed `prod` replay) | `IMPLEMENTED` | `UNIT_TESTED` / DB `BLOCKED` | `_event_too_old` & SSRF unit-tested; duplicate webhook/DB flow in `test_phase1_1_integration.py` |
| SQL Guard AST validator (`backend/sql_guard.py`) | `TESTED` | `UNIT_TESTED` | `test_sql_guard.py` passed |
| SQL agent DB role (`finmind_agent_ro`) & pool-reuse hygiene | `IMPLEMENTED` | `BLOCKED` (Live PG) | Real PG role/pool tests written in `tests/test_phase1_1_integration.py`; requires Postgres |
| Hybrid AI Advisor (`backend/chatbot.py` + `rag.py` + Groq) | `IMPLEMENTED` | `NOT_STARTED` (Eval) | No golden-set groundedness/injection eval yet (**Phase 4 / 9**) |
| Nightly anomaly detection (`backend/analytics.py`) | `TESTED` | `UNIT_TESTED` | Pure unit tests verified in Phase 0 |
| 4-week spending forecast (`AutoARIMA`) | `IMPLEMENTED` | `BLOCKED` (Worker) | End-to-end Celery/Redis run not verified locally |
| Enhanced Home Dashboard (`web/src/components/Dashboard.tsx`) | `TESTED` | `UNIT_TESTED` | Vitest + `tsc --noEmit && vite build` passed |
| RBAC (`users.role` + fresh-DB `require_admin` on 12 DE routes) | `TESTED` | `UNIT_TESTED` / DB `BLOCKED` | Unit-tested in `test_de_api.py` & `test_phase1_security.py`; live DB matrix blocked locally |
| `audit_logs` table (Alembic `0004`) | `IMPLEMENTED` | `UNIT_TESTED` (DDL) / App-level | **App-level append-only only** (not DB-role tamper-proof yet; **Phase 9**) |
| Decoupled versioned encryption (`ENCRYPTION_KEY`, `v2:<kid>:`, rotation) | `TESTED` | `UNIT_TESTED` | **Phase 1.1 fix:** fails closed in `prod` if missing or `== SECRET_KEY`; unknown `kid` fails safely |
| Security headers, `X-Request-ID`, error envelope, JSON redacting logs | `TESTED` | `UNIT_TESTED` | Verified in `test_phase1_security.py`; `nginx.conf` inheritance fixed |
| DE execution boundary (`DE_EXECUTION_ENABLED=false` temp mitigation) | `TESTED` | `UNIT_TESTED` | **Phase 1.1 fix:** `retry_batch` checks boundary first (`503`); banner shown in UI; full repair **Phase 7** |
| `DataEngineeringDashboard.tsx` (`401` vs `403` split + boundary banner) | `TESTED` | `UNIT_TESTED` | Vitest (`6/6`) + Vite build pass |
| Tax/CA zero fabrication & canonical `money.py` / `money.ts` | `TESTED` | `UNIT_TESTED` | Zero hardcoded defaults, real TDS compare, zero fake tool traces |
| Browser Document Vault (interim **local prototype** only) | `IMPLEMENTED` | `UNIT_TESTED` | **Phase 1.1 fix:** real uploads/paste **disabled for authenticated users** until **Phase 2**; synthetic demo preserved in Guest Mode |
| Alembic migrations (`0001`–`0004`) | `IMPLEMENTED` | `UNIT_TESTED` (Offline DDL) / `BLOCKED` (Live PG) | Clean/incremental offline DDL verified; live `upgrade`/`downgrade`/`re-upgrade` added to CI |
| Data Engineering PySpark Medallion ETL (`data_engineering/`) | `RUNTIME_VERIFIED` | `RUNTIME_VERIFIED` (Local) | `10/10` PySpark tests passed in Phase 0 (`356.46s`); not re-run in Phase 1.1 |
| Legacy Streamlit UI (`frontend/`, `Dockerfile.frontend`) | `IMPLEMENTED` | Frozen | Per ADR-0001 |
| Docker Compose full stack & `data-engineering` profile | `BLOCKED` | `BLOCKED` | Docker daemon not running locally (`//./pipe/docker_engine`) |
| Dependency CVE scans (`pip-audit` / `npm audit`) | `BLOCKED` | `BLOCKED` (Offline) | Added non-blocking CI audit steps; leftover legacy pkgs noted in local `venv` |

## 2. Authoritative Remaining V2 Roadmap (Phases 2–10)

| Phase | Name | Status |
|---|---|---|
| Phase 2 | Intelligent Document Processing and Financial Evidence Vault | `IMPLEMENTED` (`UNIT_TESTED`; OCR & live PG/Redis integration `BLOCKED` locally; `DOCS_REAL_UPLOADS_ENABLED=false`) |
| Phase 2.1 | Document Intelligence Hardening | `IMPLEMENTED` (`UNIT_TESTED`; `16/16` pass; 32-doc frozen holdout `F1=0.976`; mature PDF wheels & OCR `BLOCKED` offline) |
| Phase 3 | Versioned Financial Knowledge Base and Deterministic Tax Engine | `IMPLEMENTED` (`UNIT_TESTED`; Alembic `0006` offline DDL ok; live PG/pgvector & CA sign-off `BLOCKED` / pending) |
| Phase 4 | Advanced Unified Financial AI Agent | `IMPLEMENTED` (`UNIT_TESTED`; Alembic `0007` offline DDL ok; 31 tools + SSE + 150-task synthetic eval; `AGENT_V2_PRIVATE_DATA_ENABLED=false`) |
| Phase 4.1 | Real Agent Intelligence, Live Evaluation & Reliability | `IMPLEMENTED` (`IMPLEMENTED BUT NOT LIVE-VERIFIED`; 80-prompt frozen holdout + Groq runner ready; `GROQ_API_KEY` missing & PG/Redis `BLOCKED` locally) |
| Phase 5 | Financial Planning and Proactive Intelligence | `IMPLEMENTED` (`UNIT_TESTED`; `63/63` Phase 5 + `257/257` Phase 1–5 regression + `60/60` Vitest + build pass; Alembic `0008` offline DDL ok; 42 agent tools; live PG/Redis/Celery worker & live Groq `BLOCKED` locally) |
| Phase 6 | Fraud Detection and ML Engineering | `IMPLEMENTED` (`RUNTIME_VERIFIED` offline Track A IEEE-CIS `PR-AUC=0.4732` & Track B V2 `PR-AUC=0.6824`; `UNIT_TESTED` `10/10` + `267/267` Phase 1–6 suite + `60/60` Vitest + build; Alembic `0009` offline DDL ok; 44 agent tools; live PG/Redis feedback/drift & V2 Redis parity `BLOCKED` locally) |
| Phase 7 | Data Engineering and Warehouse Reliability | `IMPLEMENTED` (`UNIT_TESTED`; `6/6` Phase 7 + `273/273` Phase 1–7 suite; `100k`/`1M` exact-paise benchmarks `0 paise diff`; dedicated queue routing + `de_worker` compose service; `DE_EXECUTION_ENABLED=false` pending live Docker/PG/Redis worker run) |
| Phase 8 | Professional Product Design and UX | `IMPLEMENTED` (`UNIT_TESTED`; `65/65` Vitest; `tsc --noEmit && vite build` clean w/ **0 chunk warnings**; entry chunk `1,064.35 kB → 156.00 kB` / `46.09 kB` gzip; `Data Ops` hidden from non-admins; `de_worker` Dockerfile packaging fixed; Playwright/Lighthouse/axe browser QA `BLOCKED` locally) |
| Phase 9 | Evaluation, Observability and Reliability | `TESTED` (`CONDITIONAL PASS`; **`INTEGRATION_VERIFIED`** PG 16.15 + `pgvector 0.8.7` + Redis 7 DB `15`: `105/105` integration tests, `0/33` base tables to `finmind_agent_ro`, `0001→0009→0003→0009`; **Live Groq:** `51/80` on `openai/gpt-oss-20b`, `12/14` slice on `120b`, 6 policy regex gaps fixed, tool schemas `-72%` to `-86%`; **Frontend:** `66/66` Vitest, `npm audit --omit=dev` `0` vulns, live webview QA; **`SECRET_SCAN_HITS: 0`**; `docker build` TLS / `bandit` / `pip-audit` / `OCR` / `axe-core` remain `BLOCKED`) |
| Phase 9.1 | Final Live Agent Reliability Optimization | `TESTED` (`CONDITIONAL PASS`; tax schemas `37,063 → 18,032` chars (`-51.3%`), exact `run_sql_query` view contract, isolated `--with-pg-sql` `finmind_agent_ro` adapter, prose fixes, `6/6` unseen security paraphrases `<1ms`; live **`gpt-oss-120b`**: `13/16` raw (`14/16` semantic) paraphrase set + `ho-16/41/45/46/47/48/66/31/35/37` PASS (`ho-23` comma, `ho-33` IST); `20 passed in 9.54s`; `20b` hit daily TPD quota) |
| Phase 10 | Deployment and Professional Portfolio Release | `TESTED` (`CONDITIONAL PASS` — **FINAL RELEASE**; single clean **`105/105`** live PG16/Redis15 pass (`112.68s`), clean **`302/302`** offline backend pass (`54.04s`), **`66/66`** Vitest; `README.md`, `CHANGELOG.md`, `ARCHITECTURE.md`, `DEPLOYMENT.md`, `TECHNICAL_CASE_STUDY.md`, `DEMO_SCRIPT.md`, `RESUME_PROJECT_BULLETS.md` (9 roles), `INTERVIEW_GUIDE.md`, `RELEASE_EVIDENCE.md`, `0` broken links, `0` secrets/history hits, verified screenshot `docs/assets/finmind-mobile-overview.png`) |
