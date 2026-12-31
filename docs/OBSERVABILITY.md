# FinMind AI — Observability, Logging, Health & Error Handling (Phase 9)

> Last updated: **2026-12-31**

## 1. Structured Logging & PII Redaction

- **Formatter:** `RedactingJsonFormatter` (`backend/logging_util.py`) emits structured JSON logs with timestamp, level, logger name, message, and correlation `request_id`.
- **Redaction coverage:** Scrubs Bearer/JWT tokens, API secrets, database connection URLs, PAN, Aadhaar, and card numbers before log emission.
- **Task error safety:** `redact_sensitive()` wraps persisted Celery failure strings in `backend/tasks.py`.
- **Verification tier:** `UNIT_TESTED` (`tests/test_phase1_security.py`).

## 2. Request Correlation & Error Envelope

- Every FastAPI response attaches `X-Request-ID` (propagated if supplied, otherwise generated UUIDv4).
- Errors return a consistent structured JSON envelope without leaking stack traces or internal SQL/table details.
- Anti-enumeration: `/auth/login` returns identical `401` payloads (excluding per-request `request_id`). Live verified in `tests/test_api.py` (`33/33` against live PG 16 + Redis 7 DB `15`).

## 3. Health, Readiness & Degraded Modes

| Endpoint | Purpose | Behavior |
|---|---|---|
| `GET /health` | Liveness probe | Lightweight process check; returns `200` + security headers + `X-Request-ID`. |
| `GET /ready` | Readiness probe | Checks PostgreSQL and Redis connectivity. |
| `GET /api/agent/config` | Feature-gate & provider visibility | Exposes safe boolean flags (`private_data_gate_open`, `provider_configured`, etc.) without secrets. |
| `GET /api/risk/policy` | Active fraud policy metadata | Returns active `model_version` (`a5c138cbc1af`), policy version (`risk-policy-v2.0`), and `auto_block_enabled: false`. |
| `GET /api/data-engineering/health` | Admin-only DE runtime health | Enforces DB-backed `require_admin` (`403` for non-admin users). |

## 4. OpenTelemetry & Tracing Status

- `opentelemetry` package is installed in the Python venv (`Phase 4` baseline probe confirmed `opentelemetry=True`).
- External OTLP collector/APM backends (Datadog, Grafana Cloud, Honeycomb) are **not provisioned** to comply with the zero-paid-cloud policy.

## 5. Failure-Handling & Alerting Guarantees

- **Redis outage on JWT revocation:** `bl:*` check fails closed (`503`) rather than allowing revoked tokens.
- **Redis outage on DE triggers:** Rate limiter fails closed (`503`).
- **GROQ outage / missing key:** Unified agent still serves deterministic `fast_path` tools (zero LLM call) and returns explicit `unavailable` status for `standard` LLM queries without fabricating answers.
- **Missing `FY 2026-27` sign-off:** Tax API returns `409 Conflict` by default (`requires_review`).
- **ML artifact tampering:** `FraudScorer` verifies SHA-256 checksums against `ml_models/registry/manifest.json` on startup.

## 6. Operational Gaps (Non-Blocking for Portfolio Demo)

- No persistent Prometheus/Grafana scrape stack or automated alerting channel configured locally.
- Live container log aggregation across `backend`, `celery_worker`, and `de_worker` remains `BLOCKED` locally by host-proxy TLS preventing `docker build -f Dockerfile.data-engineering`.
