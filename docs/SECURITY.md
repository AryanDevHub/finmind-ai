# FinMind AI — Security Architecture & Closure Register

> Last independently reviewed: **2026-12-31 (Phase 10)**
> See full live evidence in [SECURITY_VALIDATION.md](SECURITY_VALIDATION.md) and [RELEASE_EVIDENCE.md](RELEASE_EVIDENCE.md).
>
> **Important honesty note:** Controls backed only by mocks or offline DDL are marked `UNIT_TESTED` — **not** `INTEGRATION_VERIFIED`. `audit_logs` is **application-level append-only** (no UPDATE/DELETE routes or ORM mutations); it is **not** yet DB-role tamper-proof because the app currently connects as the table owner.

## 1. Existing Security Controls (Source-Verified)

| Area | Control | Verification Tier |
|---|---|---|
| Passwords | SHA-256 pre-hash + bcrypt(12), dummy-hash timing equalization, thread-offloaded | `IMPLEMENTED` (DB tests `BLOCKED` locally) |
| Access Tokens | 15m HS256 JWT w/ `jti` + Redis `bl:*` blacklist (fails closed `503` on Redis outage) | `UNIT_TESTED` (live Redis test `BLOCKED` locally) |
| Refresh Tokens | 384-bit opaque HttpOnly `SameSite=Strict` cookie; SHA-256 hashed in DB; rotation + reuse family revocation | `IMPLEMENTED` (live DB test in `test_security.py`, `BLOCKED` locally) |
| CSRF Defense | `verify_csrf_origin()` blocks cross-site/disallowed `Origin` & `Referer` on `/auth/refresh` & `/auth/logout` | `UNIT_TESTED` |
| WebSocket Auth | One-time 30s Redis ticket (`getdel`) + `Origin` validation + logout close channel | `IMPLEMENTED` (live WS test `BLOCKED` locally) |
| Tenant Isolation | App-layer `WHERE user_id = ...` + `agent_readonly_session` (`finmind_agent_ro`, `READ ONLY`, GUC + `RESET ROLE` cleanup) | `UNIT_TESTED` (real PG pool/role tests in `test_phase1_1_integration.py`, `BLOCKED` locally) |
| SQL Guard | `sqlglot` AST allow-list, single `SELECT`, view allow-list, `LIMIT <= 100`, AST regen | `UNIT_TESTED` (`test_sql_guard.py` pass) |
| Encryption at Rest | AES-256-GCM, random 96-bit nonce, decoupled `ENCRYPTION_KEY` (`v2:<kid>:`), `PREVIOUS_ENCRYPTION_KEYS`, legacy `v1` decrypt, **fails closed in `prod`** if missing or equal to `SECRET_KEY` | `UNIT_TESTED` |
| RBAC | `users.role` (`user`/`admin`) + `require_admin` fresh DB lookup on all 12 `/api/data-engineering/*` routes | `UNIT_TESTED` (live two-user + admin DB matrix `BLOCKED` locally) |
| Security Headers & Errors | `X-Request-ID`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store`, HSTS in prod, nginx child-location fix | `UNIT_TESTED` |
| SSRF / Webhook Replay | `AA_BASE_URL` blocks metadata IPs & HTTP in prod; `_event_too_old` fails closed in `prod` (rejects missing/bad/stale/future timestamps) | `UNIT_TESTED` |
| Logging / Redaction | JSON formatter with request ID + scrubbing of Bearer/JWT, secrets, DB URLs, PAN, Aadhaar, cards | `UNIT_TESTED` |
| Query Cache Isolation | `qc.clear()` in `login()`, `loginAsGuest()`, `logout()`, and `onSessionExpired()` | `IMPLEMENTED` |

## 2. Security Gap & Closure Register

| ID | Severity | Status | Finding & Phase 1.1 Verification | Target Phase |
|---|---|---|---|---|
| **SEC-01** | **HIGH** | **`INTEGRATION_VERIFIED`** | RBAC on all 12 `/api/data-engineering/*` routes via DB-backed `require_admin`. Verified live on PG 16 + Redis 7 (`5/5` `tests/test_phase1_1_integration.py`, incl. admin demotion). | Closed |
| **SEC-02** | **HIGH** | `IMPLEMENTED` (Phase 2.1 hardened, gated) | Backend encrypted vault (`backend/documents/storage.py`, AES-256-GCM `v2:<kid>:`, randomized keys outside web root, Alembic `0005`); deletion explicitly noted as best-effort overwrite+unlink (no guarantee of physical erasure on SSD/CoW/snapshots); cancel/delete race check + active latest-version retrieval filter added. `DOCS_REAL_UPLOADS_ENABLED=false` until live PG/Redis & CVE CI pass. | CI / **Phase 1.1 closure** |
| **SEC-03** | **MEDIUM** | `UNIT_TESTED` | **Phase 1.1 fix:** `Settings._prod_checks()` and `encryption._active_key()` now **fail closed** in `prod` if `ENCRYPTION_KEY` is missing or equals `SECRET_KEY`. Unknown `kid` fails safely (`ValueError`). | Ops key provisioning |
| **SEC-04** | **MEDIUM** | `UNIT_TESTED` (DB `BLOCKED`) | `_event_too_old()` fails closed in `prod`. Duplicate webhook delivery & live signature tests require Postgres (`test_phase1_1_integration.py`). | CI / Phase 1.1 closure |
| **SEC-05** | **MEDIUM** | `UNIT_TESTED` (Partial) | DE trigger rate limiter fails closed (`503`) on Redis outage; preview/chat/bank-connect limiters remain to tune in **Phase 9**. | Phase 9 |
| **SEC-06** | **MEDIUM** | `UNIT_TESTED` | Hardcoded real-login guest credentials removed from `AuthScreen.tsx`; `components.test.tsx` asserts absence. | Complete |
| **SEC-07** | **MEDIUM** | `UNIT_TESTED` | OWASP upload validation (ext/MIME/magic bytes/size/pages), active PDF JS/Launch blocking, `DOCUMENT_REQUIRE_MATURE_PDF_PARSER` gate, prompt-injection tagging + `<untrusted_document_data>` delimiters (defense-in-depth only; authz independent of document content), `DOCUMENT_EXTERNAL_LLM_ENABLED=false`. | **Phase 4** agent evals |
| **SEC-08** | **LOW** | `IMPLEMENTED` (Partial) | `.env.example` uses placeholders; `docker-compose.yml` still defaults `DE_PSEUDONYM_SALT` for local profile. Harden prod salt check in **Phase 7**. | Phase 7 |
| **SEC-09** | **LOW** | `BLOCKED` (Open) | App connects as table owner (exempt from non-`FORCE` RLS); `audit_logs` is app-level append-only only (not DB-role immutable/tamper-proof). Non-owner runtime DB role & `FORCE RLS` scheduled for **Phase 9**. | **Phase 9** |
| **SEC-10** | **LOW** | `IMPLEMENTED` (App-level) | `audit_logs` table added in Alembic `0004` + redacting `backend/audit.py`. Needs live DB write verification & non-owner DB privilege revocation (`REVOKE UPDATE, DELETE`) before calling tamper-resistant. | CI / Phase 9 |
| **SEC-11** | **MEDIUM** | `BLOCKED` | Online dependency CVE scans (`pip-audit`, `npm audit`) blocked offline (no network / `pip-audit` not installed). Added non-blocking CI audit steps. Note leftover legacy pkgs in local `venv` (`python-jose`, `ecdsa`, `rsa`, `urllib3==1.26.20`, `chromadb`, `passlib`). | **Phase 10** / CI |
| **SEC-12** | **LOW** | `UNIT_TESTED` | Phase 3 CSV audit pack export neutralizes OWASP formula injection (`=`, `+`, `-`, `@`, `\t`, `\r` prefixed with `'`); `tax_calculation_records` have `REVOKE ALL` from `finmind_agent_ro`; `FY 2026-27` unverified rule package returns `409 Conflict` by default. | CI / Live PG verification |
| **SEC-13** | **MEDIUM** | `UNIT_TESTED` (Live PG/LLM `BLOCKED`) | Phase 4 Unified Agent enforces fail-closed `AGENT_V2_PRIVATE_DATA_ENABLED=false`, hard pre-LLM policy gate, `FORBIDDEN_MODEL_ARG_KEYS`, deterministic verifier, `REVOKE ALL` on `agent_*` memory tables (Alembic `0007`), and removes `answerCaAdvisor` from authenticated UI mode. | CI / Live Groq & PG red-team |
| **SEC-14** | **LOW** | `UNIT_TESTED` (Live PG/Worker `BLOCKED`) | Phase 5 planning migration `0008_phase5_planning` executes `REVOKE ALL` on all 6 planning tables (`financial_goals`, `recurring_transaction_patterns`, `loan_profiles`, `saved_financial_scenarios`, `financial_insights`, `notification_preferences`) from `finmind_agent_ro`; loan amortization CSV export neutralizes formula injection via `csv_safe_cell()`; scenarios strictly set `mutates_records=False` and avoid investment-return guarantees. | CI / Live PG two-user planning isolation & Celery run |
| **SEC-15** | **LOW** | `UNIT_TESTED` (Live PG/Redis `BLOCKED`) | Phase 6 enforces SHA-256 artifact checksum verification & schema validation on startup (`scorer.py`, `registry.py`), prohibits pickle/joblib loading and auto-promotion, hard-disables automated payment blocking (`RiskPolicy.auto_block_enabled=False`), isolates `/api/risk/feedback` by `user_id`, protects `/api/risk/admin/*` with DB-backed `require_admin`, and executes `REVOKE ALL` on `risk_alert_feedback`, `ml_model_registry`, and `ml_drift_reports` from `finmind_agent_ro` (Alembic `0009`). | CI / Live PG feedback & drift persistence |
| **SEC-16** | **LOW** | `UNIT_TESTED` (Live Docker/PG `BLOCKED`) | Phase 7 isolates DE execution onto dedicated Celery queue `data_engineering` (never mounts Docker socket in API container), preserves `DE_EXECUTION_ENABLED=false`, removes insecure default salt on `de_worker`, uses `READ ONLY` + `amount::text` + PII-excluded extraction (`postgres_extractor.py`), and emits PII-free OpenLineage-compatible JSONL (`lineage.py`). | CI / Docker `de_worker` build & live E2E |
