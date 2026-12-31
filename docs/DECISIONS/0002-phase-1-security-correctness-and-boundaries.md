# ADR-0002: Phase 1 Security, Financial Correctness & Execution Boundaries

- **Status:** Accepted
- **Date:** 2026-12-31
- **Context:** Phase 1 remediation following Phase 0 baseline audit (`SEC-01` through `SEC-10`).

## Key Decisions

1. **RBAC (`user` vs `admin`) with Fresh DB Lookup for Privileged Ops:**
   - Add `users.role` (`user` default, `CHECK (role IN ('user', 'admin'))`) via Alembic `0004_phase1_rbac_and_audit`.
   - Regular authenticated endpoints stay fast (1 Redis blacklist check via `get_current_user`).
   - All `/api/data-engineering/*` endpoints (cross-tenant warehouse analytics + job triggers) require `require_admin`, which checks current `role` and `is_active` in PostgreSQL so demotions take effect immediately.

2. **Append-Only Audit Log (`audit_logs`):**
   - Record sensitive/privileged actions (`de.pipeline.*`, `bank.connect`, `bank.revoke`, `account.reset`, `auth.logout`, and admin denials) with `actor_user_id`, `request_id`, `action`, `resource_type`, `resource_id`, `outcome`, and non-secret metadata.

3. **Encryption Key Separation & Versioning (`backend/encryption.py`):**
   - Support dedicated `ENCRYPTION_KEY` (+ optional `ENCRYPTION_KEY_ID`, default `k1`) decoupled from JWT `SECRET_KEY`.
   - New ciphertexts use versioned format `v2:<kid>:<base64(nonce+ciphertext+tag)>`.
   - Decryption supports `PREVIOUS_ENCRYPTION_KEYS` and legacy unversioned `v1` ciphertexts derived from `SECRET_KEY` so existing encrypted bank consent artifacts remain readable during migration.

4. **Operational Backend vs Data Processing Execution Boundary:**
   - `Dockerfile.backend` intentionally excludes PySpark/Java and `data_engineering/`.
   - Introduce `DE_EXECUTION_ENABLED` (default `false` in lean deployments). When disabled (or `data_engineering` is not installed), `/api/data-engineering/pipeline/{run,backfill,retry}` fail explicitly with HTTP `503` instead of returning `202` for jobs that crash with `ModuleNotFoundError`.
   - Pipeline exceptions persisted to `analytics_meta.pipeline_runs.error_message` are sanitized (never exposing DSNs, tokens, or tracebacks).

5. **Zero Fabrication & Strict Demo Isolation in Tax/CA/Vault:**
   - Remove all hardcoded financial defaults (`₹18.4L`, `₹1.96L`, `₹96k`, etc.), fabricated audit strings, and fabricated `run_sql_query` / `semantic_search_transactions` tool traces.
   - Missing financial values remain explicitly `null` (`unknown`).
   - Namespace browser Document Vault by scope (`guest` vs `user:<id>`), stop auto-seeding sample docs for authenticated accounts, and provide explicit legacy vault **Export / Import / Delete** actions (no silent migration).
   - Remove hardcoded real-login guest credentials from `AuthScreen.tsx`; guest mode uses only the isolated in-memory `demoData.ts` store.

6. **Canonical Financial Arithmetic Conventions:**
   - Currency: `INR` (`₹`), minor unit: integer paise (`1 INR = 100 paise`).
   - Timezone: `Asia/Kolkata` for calendar/day/month/FY boundaries; UTC in database storage.
   - Financial Year: Indian FY (`YYYY-YY`, April 1 – March 31).
   - Rounding: `ROUND_HALF_UP` for statutory tax/currency outputs (`backend/money.py`, `web/src/lib/money.ts`).

7. **Security Hardening & Observability:**
   - CSRF `Origin` validation on cookie-authenticated endpoints (`/auth/refresh`, `/auth/logout`).
   - WebSocket `Origin` validation alongside single-use ticket auth.
   - Webhook timestamp replay protection fails closed in `prod` (rejects missing/invalid/stale timestamps).
   - DE trigger rate limiter fails closed (`503`) on Redis outage.
   - Request ID middleware (`X-Request-ID`), JSON structured logging with PII/secret redaction, consistent error envelope (`detail`, `error_code`, `request_id`), and fixed `web/nginx.conf` security-header inheritance.

## Consequences

- Existing `users` rows default safely to `role = 'user'`; administrators must be promoted explicitly via DB/migration ops tooling (never self-registered via API).
- Existing API routes and response fields remain backward-compatible (`UserOut.role` and error `error_code`/`request_id` are additive).
- Data Ops UI displays an explicit `403` admin-required state for non-admin accounts.
