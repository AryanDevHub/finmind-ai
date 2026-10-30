# FinMind AI

> Multi-user personal finance platform with an explainable fraud model, real-time WebSocket fraud alerts on bank-synced transactions, a text-to-SQL AI advisor, budgets, anomaly detection and forecasts.

![CI](https://github.com/aryandevhub/finmind-ai/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-async-green)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)
![License](https://img.shields.io/badge/License-MIT-yellow)

> **Demo:** run it locally with `docker compose up --build` (see below). A hosted demo needs a paid background worker; see [Deployment](#deployment).

---

## What it does

- **Bank sync (RBI Account Aggregator, Setu sandbox).** Consent flow, webhook-driven data fetch, de-duplicated import, fraud scoring of every imported transaction.
- **Real-time fraud alerts.** Flagged transactions are pushed to open dashboards over a WebSocket (FastAPI + Redis pub/sub), with a reconnect backlog.
- **Explainable fraud model.** LightGBM exported to ONNX, isotonic-calibrated, with per-transaction TreeSHAP factors shown in the UI.
- **AI advisor.** An LLM (`openai/gpt-oss-120b` on Groq) writes read-only SQL against per-user views. Generated SQL is parsed and allow-listed before it reaches Postgres.
- **Budgets, anomaly detection, forecasts**, plus pgvector semantic search over transactions.

---

## Model performance

Held-out **chronological** test split (train → calibration → test), **simulated behavioural data**.

| Metric | Value |
|---|---|
| ROC-AUC / PR-AUC | 0.879 / 0.377 (test prevalence 0.4%, so PR-AUC is about 86x the random baseline) |
| Precision / recall at the flag threshold | 0.41 / 0.46 |
| Calibration (ECE) | 0.097 raw → 0.0006 after isotonic regression |
| Velocity-feature ablation (PR-AUC) | 0.283 (static features) → 0.377 (with velocity features) |
| Recall by attack type | card testing 0.93 · account takeover 0.61 · spree 0.10 · slow drip 0.03 |
| Serving latency (1 thread) | ONNX 0.009 ms · TreeSHAP 1.1 ms |

Source: `ml_models/model_metrics.json`. Reproduce with `python ml_models/train_fraud_model.py`.

### Limitations (read this)

- **The data is a simulation I wrote.** The numbers show the pipeline works end to end, not real-world accuracy. Real fraud data would change them.
- **Slow-drip and spree attacks are mostly missed** (recall 0.03 and 0.10). The velocity features are built for burst patterns such as card testing.
- **Scores on manually typed transactions are a "risk estimate".** Nobody defrauds themselves by typing an expense, so the model is meaningful mainly for **bank-synced** transactions, which is where live alerts come from.
- If the model files are missing the API refuses to start in `ENVIRONMENT=prod`. Outside prod it logs an error and reports `model_version = "fallback-heuristic"`.

---

## Tech stack

| Layer | Technology |
|---|---|
| Fraud model | LightGBM → ONNX Runtime, isotonic calibration, native TreeSHAP |
| Real-time | FastAPI WebSockets, Redis pub/sub, one-time ticket auth |
| LLM agent | Groq (`openai/gpt-oss-120b`), `sqlglot` SQL allow-list, read-only DB role and views |
| Search | pgvector + `all-MiniLM-L6-v2` embeddings |
| Auth | PyJWT access tokens, rotating refresh tokens with reuse detection, Redis token blacklist, bcrypt |
| Backend | FastAPI, SQLAlchemy 2.0 (async), Alembic |
| Data | PostgreSQL 16 + pgvector, Redis |
| Background jobs | Celery + beat (embeddings, budgets, anomalies, forecasts, bank-sync scoring) |
| Frontend | React, TypeScript, Tailwind, Framer Motion, TanStack Query (Vite) |
| Testing | pytest (backend), Vitest + Testing Library (frontend), GitHub Actions CI |
| Packaging | Docker Compose (API, worker, web/nginx, Postgres, Redis) |

---

## Architecture

```
Browser (React) ──/api──▶ nginx ──▶ FastAPI
   ▲  └─ WebSocket /api/ws/alerts (ticket auth)      ├─ Postgres + pgvector
   │                                                 ├─ Redis (sessions, rate limits, velocity, pub/sub)
   └──────────── fraud_alert push ◀── Redis pub/sub ─┤
                                                     └─ Celery worker (+ beat)
Bank sync:  AA consent → webhook → Celery fetch → score (velocity features) → insert → alert push
```

**Security notes (accurate scope):**
- Tenant isolation is enforced in the **application layer** (every query filters by the authenticated `user_id`). Row-level security is defence in depth for the SQL-agent views only, not the primary control.
- Bank consent artifacts are encrypted with AES-256-GCM (key derived from `SECRET_KEY`) before storage.
- Refresh tokens rotate on every use; presenting an already-used token revokes the whole family.
- If Redis is unreachable, authentication fails closed (HTTP 503).

---

## Running with Docker (recommended)

```bash
git clone https://github.com/aryandevhub/finmind-ai.git
cd finmind-ai
cp .env.example .env
# set SECRET_KEY (>= 32 chars):  python -c "import secrets; print(secrets.token_hex(32))"
# set GROQ_API_KEY for the AI advisor
docker compose up --build
```

- App: http://localhost:8080
- API docs: http://localhost:8000/docs

Stop with `docker compose down` (keeps data) or `docker compose down -v` (wipes data).

## Running locally (no Docker)

```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # set SECRET_KEY, DATABASE_URL, REDIS_URL
alembic upgrade head
uvicorn backend.main:app --reload                     # API on :8000
celery -A backend.celery_app worker --beat -l INFO    # background jobs
cd web && npm ci && npm run dev                       # UI on :5173
```

Live-alert demo: `python scripts/demo_card_testing.py <username> <password>` with the app open.

## Tests

```bash
pytest -v                       # backend (needs Postgres + Redis, see CI config)
cd web && npm test              # frontend
```

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `SECRET_KEY` | Yes | JWT signing and AES key source, at least 32 characters, no default |
| `DATABASE_URL` | Yes | Postgres connection string |
| `REDIS_URL` | Yes | Redis connection string |
| `ENVIRONMENT` | No | `dev` (default), `test`, or `prod` (strict model loading, AA credentials required) |
| `COOKIE_SECURE` | No | `true` by default; set `false` only for plain-HTTP local dev |
| `GROQ_API_KEY` | For chat | From console.groq.com |
| `AA_API_KEY`, `AA_API_SECRET`, `AA_WEBHOOK_SECRET` | For bank sync | Setu sandbox credentials |

## Deployment

`render.yaml` defines the API, Redis, web and (paid) Celery worker. Render background workers are not free, so without the worker, embeddings, budgets, forecasts and bank-sync scoring do not run. The free-tier option is demo mode via `docker compose up`.

---

## Author

**Aryan**: [GitHub](https://github.com/aryandevhub)