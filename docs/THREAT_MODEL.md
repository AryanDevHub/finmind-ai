# FinMind AI — Threat Model (STRIDE)

> Scope: Full-stack FinMind AI platform across Phases 0–10.
> Last updated: **2026-12-31 (Phase 9)**
> Live verification summary: `105/105` PG16/Redis7 integration tests pass, `0/33` public tables accessible to `finmind_agent_ro`, `npm audit --omit=dev` `0` vulnerabilities, `SECRET_SCAN_HITS: 0`, AES-256-GCM `v2:` tamper/unknown-kid rejected, and 6 pre-LLM prompt-policy regex bypasses discovered by live Groq eval were tightened in `backend/agent/policies.py`. See [SECURITY_VALIDATION.md](SECURITY_VALIDATION.md).

## 1. Trust Boundaries

1. **Browser ↔ nginx / FastAPI:** Untrusted client input, JWT bearer tokens, HttpOnly refresh cookies, WebSocket upgrades.
2. **FastAPI ↔ Setu AA Gateway & Webhooks:** External network boundary; HMAC-signed webhooks + SSRF-checked `AA_BASE_URL`.
3. **FastAPI ↔ Groq LLM API:** External third-party model provider; PII egress risk & untrusted output.
4. **LLM Output ↔ PostgreSQL (`agent_*` views):** Untrusted SQL crossing into `finmind_agent_ro` sandbox.
5. **Uploaded Documents / Retrieved Chunks ↔ AI Agent / Tax Engine:** Untrusted data (prompt injection, parser exploits, malformed values). **Authenticated real uploads disabled until Phase 2.**
6. **Operational DB ↔ Data Engineering Pipeline:** Cross-tenant read boundary (`DE_EXECUTION_ENABLED=false` temporary mitigation in lean runtime; full boundary redesign in **Phase 7**).
7. **Standard User ↔ Administrator Data Ops Routes:** Enforced via DB-backed `require_admin`.

## 2. STRIDE Threat Register

| Category | Threat | Control (Current) | Verification Tier & Next Phase |
|---|---|---|---|
| **Spoofing** | Forged JWT or refresh token replay | HS256 w/ >=32-char secret, 15m TTL, Redis `bl:*` (fail-closed), rotating refresh family revocation | `IMPLEMENTED` / live DB `BLOCKED` locally (CI) |
| **Spoofing** | Cross-site cookie CSRF (`/auth/refresh`, `/auth/logout`) | `verify_csrf_origin()` + `SameSite=Strict` cookie | `UNIT_TESTED` |
| **Spoofing** | Forged / replayed AA webhook | HMAC check + `_event_too_old()` fail-closed in `prod` | `UNIT_TESTED` / live DB `BLOCKED` locally |
| **Spoofing** | Cross-site WebSocket hijacking | One-time 30s Redis ticket (`getdel`) + `Origin` check | `IMPLEMENTED` / live Redis `BLOCKED` locally |
| **Tampering** | SQL injection via LLM Text-to-SQL | Dual sandbox (`sqlglot` AST allow-list + regen + `finmind_agent_ro` READ ONLY + 3s timeout) | `UNIT_TESTED` / real PG role test `BLOCKED` locally |
| **Tampering** | Prompt injection in descriptions / docs | Hard pre-LLM policy gate + `<untrusted_data>` framing + `FORBIDDEN_MODEL_ARG_KEYS` + verifier + `DOCUMENT_EXTERNAL_LLM_ENABLED=false` | `UNIT_TESTED` (150-task suite) / live Groq red-team `BLOCKED` |
| **Tampering** | LLM hallucinating tax/audit numbers | Authoritative backend `Decimal` tax engine (`backend/financial/`, Sec 288A/288B, `FY 2026-27` gated `409`); CSV formula-injection neutralization | `UNIT_TESTED` (100+ scenarios) / **Phase 4** agent tool binding |
| **Repudiation** | Disputed privileged ops / consent revoke | `audit_logs` (application-level append-only, **not** DB-role tamper-proof yet) | `IMPLEMENTED` / DB immutability **Phase 9** |
| **Info Disclosure** | Cross-tenant data leak / pooled GUC leak | App-layer `WHERE user_id = ...`, explicit `set_config` + `RESET ROLE`, `qc.clear()` on login/logout/guest switch | `UNIT_TESTED` / live PG pool test `BLOCKED` locally |
| **Info Disclosure** | Sensitive doc leak via shared `localStorage` | Namespaced `v2` keys; real uploads disabled for authenticated users; explicit legacy Export/Delete | `UNIT_TESTED` / encrypted vault **Phase 2** |
| **Info Disclosure** | Secrets/PII in logs or task error columns | `RedactingJsonFormatter` + `redact_sensitive()` in `tasks.py` | `UNIT_TESTED` |
| **DoS** | Expensive DE job / LLM flooding | Admin-only DE routes, `DE_EXECUTION_ENABLED=false` lean boundary, fail-closed DE rate limiter | `UNIT_TESTED` / **Phase 7 & 9** |
| **Elevation of Privilege** | Ordinary user hitting Data Ops / self-promoting `role` | `UserRegister` excludes `role`; `require_admin` checks fresh DB `role` | `UNIT_TESTED` / live matrix `BLOCKED` locally |

## 3. Safety Guarantee

FinMind AI **does not** execute real money transfers, bank blocks, brokerage trades, or ITR e-filings. Payment shield and sandbox bank flows remain strictly simulated.
