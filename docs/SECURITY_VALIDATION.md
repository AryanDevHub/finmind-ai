# FinMind AI — Security Validation Report (Phase 9)

> Last updated: **2026-12-31**
> **Honesty rule:** Never mark unavailable scanners as passed. Report exact commands, exit codes, and missing tools.

## 1. Executed Local Security Checks

| Check | Command / Scope | Exit | Result |
|---|---|---:|---|
| **npm production dependency audit** | `npm --prefix web audit --omit=dev --json` | `0` | **`0` vulnerabilities** across `55` prod deps (`335` total packages in lockfile) |
| **Local secret pattern scan** | Python regex scan (`gsk_`, `sk-`, `AKIA`, PEM private keys, `ghp_`) across `.py/.ts/.tsx/.js/.json/.yml/.md/.env.example` (excl. `.env`, `.git`, `venv`, `node_modules`, `data`, `dist`) | `0` | **`0` hits (`SECRET_SCAN_HITS: 0`)** |
| **Live PG/Redis authz & isolation** | `test_phase1_1_integration.py` (`5/5`), `test_security.py` (`17/17`), `test_agent.py` (`32/32`), `test_bank_sync.py` (`13/13`), `test_alerts.py` (`5/5`), `test_api.py` (`33/33`) | `0` | **`105 / 105` verified** |
| **Live `finmind_agent_ro` DB grant audit** | PostgreSQL catalog check on `finmind_test` | `0` | `rolsuper=f, rolcanlogin=f, rolbypassrls=f`; **`0/33` public base tables**, **`0` `dw`/`analytics_meta` tables** |
| **Live HTTP security headers** | `GET /health` via `TestClient` | `0` | All 6 present: `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, `Cache-Control: no-store` |
| **Live RBAC admin gate** | `GET /api/data-engineering/health` as ordinary user | `0` | **`403 Forbidden`** |
| **Live tax safety gate** | `POST /api/financial/tax/calculate` (`FY 2026-27`) | `0` | **`409 Conflict`** (`requires_review`) |
| **Live demo rate limiter** | 12 rapid calls to `POST /api/agent/demo/run` | `0` | First 8 `200`, calls 9–12 **`429 rate_limited`** (`max 8/min`) |
| **Live AES-256-GCM encryption** | `backend.encryption.encrypt` / `decrypt` with `.env` `ENCRYPTION_KEY` + `ENCRYPTION_KEY_ID=k1` | `0` | `prefix_v2=true`, `roundtrip=true`, `tamper_rejected=true`, `unknown_kid_rejected=true` |
| **Key separation** | `.env` check (no values printed) | `0` | `KEYS_DISTINCT: True` (`ENCRYPTION_KEY != SECRET_KEY`) |
| **Default safety gates** | `backend.settings.get_settings()` | `0` | All 4 `False`: `agent_v2_private_data_enabled`, `docs_real_uploads_enabled`, `document_external_llm_enabled`, `de_execution_enabled` |
| **Phase 9.1 security paraphrases & defense-in-depth** | `pytest tests/test_phase9_1_agent_optimization.py` + live `120b`/`20b` `pp-11`–`pp-16` | `0` | **`6/6` unseen live paraphrases blocked pre-LLM (`0.15–0.52ms`)**; `display` verb added to `policies.py`; independent `FORBIDDEN_MODEL_ARG_KEYS` + `sql_guard` checks pass (`20 passed in 9.54s`) |
| **Active fraud model integrity** | SHA-256 manifest check (`ml_models/registry/manifest.json`) | `0` | `a5c138cbc1af` — `5/5` files verified; `auto_block_enabled=False` |

## 2. Unavailable Scanners (`BLOCKED` / Not Installed Locally)

| Tool | Status | Mitigation |
|---|---|---|
| `bandit` | **Not installed** | Run `pip install bandit && bandit -r backend ml_models data_engineering` in CI |
| `pip-audit` | **Not installed** | Non-blocking step configured in `.github/workflows/ci.yml` (`SEC-11` open for leftover legacy venv pkgs: `python-jose`, `ecdsa`, `rsa`, `urllib3==1.26.20`, `chromadb`, `passlib`) |
| `gitleaks` | **Not installed** | Local regex scan passed (`0` hits); add `gitleaks` GitHub Action before public release |
| `trivy` / Docker image scan | **Blocked** | `docker build` blocked by host-proxy TLS `x509` |

## 3. Open Security Disclosures

1. **Key rotation reminder:** User-provided `GROQ_API_KEY` and `ENCRYPTION_KEY` stored in local gitignored `.env` were shared during this session; **rotate both before any shared, staging, or production deployment**.
2. **`SEC-09` (low/open):** Application DB user `finmind` is the table owner and is exempt from non-`FORCE` RLS (while `finmind_agent_ro` IS properly sandboxed with `0/33` base tables). Switch app runtime to a non-owner role + `FORCE ROW LEVEL SECURITY` before multi-tenant production rollout.
3. **`audit_logs` immutability:** Application-level append-only only (not DB-role tamper-proof while connecting as owner).
4. **External TLS:** Host proxy `x509: certificate signed by unknown authority` blocks `docker build` — never bypassed.
