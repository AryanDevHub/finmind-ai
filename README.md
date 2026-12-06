# FinMind AI

> Multi-user personal finance platform with an explainable fraud model (benchmarked on real data), real-time WebSocket fraud alerts on bank-synced transactions, a text-to-SQL AI advisor, budgets, anomaly detection and forecasts, plus a PySpark Medallion Data Engineering & Star Schema Analytics platform.

![CI](https://github.com/aryandevhub/finmind-ai/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-async-green)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB)
![PySpark](https://img.shields.io/badge/PySpark-Medallion-E25A1C)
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
- **Personal Financial Home Dashboard.** Date-range filtering (`7D`, `30D`, `90D`, `This Month`, `All Time`, `Custom`), 6 KPI cards, interactive Recharts visualizations, **Your Financial Insights**, clickable **Top Merchants**, **Budget Utilization · Current Month**, and chart-to-ledger drill-downs.
- **Medallion Data Engineering Platform (`data_engineering/`).** PySpark Bronze/Silver/Gold ETL, declarative Data Quality & Quarantine, incremental watermarking, Star Schema Data Warehouse, FastAPI analytics router (`/api/data-engineering/*`), and Azure-ready ADLS Gen2 / Databricks / ADF artifacts.

---

## Fraud model: results on real data (IEEE-CIS)

Benchmarked on **590,540 real e-commerce transactions** (IEEE-CIS Fraud Detection, Vesta; test fraud rate 3.48%).
Chronological 70/15/15 split (train and early-stop / calibration / test), so there is no look-ahead leakage.
The decision threshold is chosen on the calibration split to maximise F1, then applied unseen to the test set.

| Model | ROC-AUC | PR-AUC (x prevalence) | Precision | Recall | ECE raw → calibrated |
|---|---|---|---|---|---|
| Logistic regression (static) | 0.741 | 0.111 (3.2x) | 0.13 | 0.27 | 0.382 → 0.0046 |
| LightGBM (static) | 0.739 | 0.110 (3.2x) | 0.17 | 0.28 | 0.032 → 0.0036 |
| LightGBM + velocity features | 0.746 | 0.114 (3.3x) | 0.14 | 0.41 | 0.032 → 0.0039 |
| LightGBM + velocity + Vesta C*/D* | **0.826** | **0.207 (5.9x)** | 0.33 | 0.39 | 0.034 → 0.0111 |

Reproduce: `python ml_models/train_ieee.py --csv <train_transaction.csv> --rich`
(dataset from Kaggle, not redistributed here). Raw outputs: `ml_models/benchmarks/`. See also the [model card](docs/MODEL_CARD.md).

**Takeaways**
- Isotonic calibration cuts expected calibration error roughly 10x, so scores behave like probabilities.
- Most of the signal comes from Vesta's engineered C*/D* features (+0.08 ROC-AUC).
- Velocity features gave only a small gain here (+0.007 ROC-AUC, no F1 change). IEEE-CIS has no true card ID, so velocity is computed on a noisy proxy (card1/2/3/5 + addr1). They are expected to help more where a real account ID exists, as in the FinMind app.
- The full-feature model is less well calibrated on test (ECE 0.011), which suggests drift between the calibration and test periods. Production use would need periodic recalibration.
- Scores are below the best Kaggle results (about 0.92 AUC) because the split is chronological rather than random and no heavy feature engineering was done.
- At the chosen threshold precision is about 0.33, so roughly two of three alerts are false alarms. Tune the threshold to your cost of missed fraud versus false alerts.

### Pipeline benchmark on simulated behavioural data

The in-app model is trained on a simulation I wrote, which lets me test attack patterns that IEEE-CIS cannot show (bursts per card).
These numbers show the pipeline works end to end, **not real-world accuracy**.

| Metric | Value |
|---|---|
| ROC-AUC / PR-AUC | 0.879 / 0.377 (test prevalence 0.4%, about 86x the random baseline) |
| Precision / recall at the flag threshold | 0.41 / 0.46 |
| Calibration (ECE) | 0.097 raw → 0.0006 after isotonic regression |
| Velocity-feature ablation (PR-AUC) | 0.283 (static) → 0.377 (with velocity) |
| Recall by attack type | card testing 0.93 · account takeover 0.61 · spree 0.10 · slow drip 0.03 |
| Serving latency (model-level, 1-thread p50; not end-to-end API latency) | ONNX 0.009 ms · TreeSHAP 1.143 ms |

Source: `ml_models/model_metrics.json`. Reproduce with `python ml_models/train_fraud_model.py`.

### Limitations (read this)

- **The deployed model is trained on simulated data.** The IEEE-CIS benchmark above is the real-data evidence; the in-app scores are not.
- **Slow-drip and spree attacks are mostly missed** (recall 0.03 and 0.10). The velocity features are built for burst patterns such as card testing.
- **Scores on manually typed transactions are a "risk estimate".** Nobody defrauds themselves by typing an expense, so the model is meaningful mainly for **bank-synced** transactions, which is where live alerts come from.
- No fairness audit has been run. Not for credit or access decisions.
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
| Data Engineering | PySpark, Delta Lake / Parquet, Star Schema DW (`dw.*`, `analytics_meta.*`), ADLS Gen2 / Databricks / ADF artifacts |
| Background jobs | Celery + beat (embeddings, budgets, anomalies, forecasts, bank-sync scoring, lazy DE pipeline runner) |
| Frontend | React, TypeScript, Tailwind, Recharts, Framer Motion, TanStack Query (Vite) |
| Testing | pytest (backend + DE), Vitest + Testing Library (frontend), GitHub Actions CI |
| Packaging | Docker Compose (API, worker, web/nginx, Postgres, Redis, optional `data-engineering` profile) |

---

## Architecture

```
Browser (React) ──/api──▶ nginx ──▶ FastAPI
   ▲  └─ WebSocket /api/ws/alerts (ticket auth)      ├─ Postgres + pgvector (+ dw.* / analytics_meta.*)
   │                                                 ├─ Redis (sessions, rate limits, velocity, pub/sub)
   └──────────── fraud_alert push ◀── Redis pub/sub ─┤
                                                     └─ Celery worker (+ beat + lazy PySpark ETL)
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

Stop with `docker compose down` (keeps data).

**Optional Data Engineering Docker Profile (Isolated):**

```bash
# Default stack remains lean without Spark/JVM; run DE on demand:
docker compose --profile data-engineering run --rm data_engineering python -m data_engineering.scripts.run_local_pipeline --records 100000
```

> Note: `docker compose config` has been validated for both the default stack and `--profile data-engineering`, but image builds, container execution, and `delake` volume persistence have **not** been runtime-verified locally because Docker Desktop was unavailable.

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
pytest -v                       # backend (needs Postgres + Redis for integration tests; unit tests run standalone)
pytest data_engineering/tests -v # Data Engineering PySpark / Quality / Warehouse suite
cd web && npm test              # frontend (Vitest + Testing Library)
cd web && npm run build         # TypeScript check + Vite production bundle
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
| `DE_ENV`, `DE_STORAGE_BACKEND`, `DE_PSEUDONYM_SALT` | For DE | Optional Data Engineering settings (`local` mode works without Azure) |
| `AZURE_STORAGE_ACCOUNT_NAME`, `AZURE_STORAGE_CONTAINER` | Azure DE only | Optional ADLS Gen2 target when `DE_ENV=azure` |

## Deployment

`render.yaml` defines the API, Redis, web and (paid) Celery worker. Render background workers are not free, so without the worker, embeddings, budgets, forecasts and bank-sync scoring do not run. The free-tier option is demo mode via `docker compose up`.

---

## Data Engineering & Medallion Analytics Platform

FinMind AI includes an isolated, modular **Data Engineering & Analytics** subsystem (`data_engineering/`) alongside its operational FastAPI application. See [`data_engineering/README.md`](data_engineering/README.md) for module-level details.

### Implementation Status

| Capability | Status | Evidence |
|---|---|---|
| Local PySpark Medallion ETL (`data_engineering/`) | **Implemented & Verified Locally** | 100,500-record synthetic run (`99,501` valid, `499` quarantined, `500` duplicates removed) |
| Data Quality Engine & Quarantine | **Implemented & Verified Locally** | 8 declarative rules, transparent quality score (`99.5%`), Parquet quarantine |
| Incremental Watermarking & Idempotent Reruns | **Implemented & Verified Locally** | Compound `(occurred_at, id)` watermarks; rerun verified 0 duplicate rows |
| Star Schema Warehouse (`dw.*` & `analytics_meta.*`) | **Implemented & Verified Locally** | SQLite local DW verified; PostgreSQL Alembic migration `0003_de_metadata` offline DDL verified |
| FastAPI Analytics Router (`/api/data-engineering/*`) | **Implemented & Tested** | 12 JWT-protected endpoints, lazy Celery dispatch, rate limiting (`tests/test_de_api.py`) |
| React Dashboards (`web/`) | **Implemented & Tested** | Enhanced Home Dashboard + Data Engineering Dashboard (`53` Vitest tests, Vite build OK) |
| Isolated Docker Profile (`Dockerfile.data-engineering`, `docker-compose.yml`) | **Configured (Runtime Pending)** | Compose config validated; image build, container run, and `delake` persistence not verified (Docker Desktop unavailable) |
| GitHub Actions CI (`.github/workflows/ci.yml`) | **Configured (Not Run on GitHub Here)** | Added `data-engineering` job (Java 17 + Python 3.11); local `pytest data_engineering/tests` passed (`10/10`) |
| ADLS Gen2, Azure Databricks & Azure Data Factory | **Azure-Ready (Not Deployed)** | Artifacts in `data_engineering/azure/` and `data_engineering/databricks/`; not provisioned in Azure |

### Extended Data Flow

```
Operational PostgreSQL (Read-Only) / CSV / Synthetic Generator
                     │
                     ▼
        Python Ingestion & Watermarks (pseudonymous user_id, PII excluded)
                     │
                     ▼
        [Bronze Layer]  Append-only raw Parquet/Delta, partitioned by ingestion_date
                     │
                     ▼
        [Silver Layer]  PySpark cleaning, UTC normalization, deterministic dedup
                     │
                     ├──▶ [Data Quality Engine] ──▶ [Quarantine Layer] (rejected rows + reasons)
                     │
                     ├──▶ [Gold Layer]          8 analytical tables (daily, monthly, category, merchant, user, fraud)
                     │
                     └──▶ [Star Schema DW]      dim_user, dim_date, dim_category, dim_merchant, fact_transactions
                                                      │
                                                      ▼
                                         FastAPI (/api/data-engineering/*) ──▶ React Dashboards
```

### Medallion Layers, Quality & Warehouse

- **Bronze (`data_engineering/spark/bronze.py`):** Preserves raw records with `batch_id`, `source_system`, `ingestion_timestamp`, and `ingestion_date` partitioning without overwriting historical raw data.
- **Silver (`data_engineering/spark/silver.py`, `cleaning.py`):** Standardizes columns, normalizes timestamps to UTC, maps category aliases, preserves legitimate negative `refund`/`reversal`/`adjustment` amounts while rejecting negative `income`/`expense`, and deduplicates deterministically via `Window.partitionBy("transaction_id").orderBy(created_at_utc DESC, ingestion_timestamp DESC)`.
- **Gold (`data_engineering/spark/gold.py`, `aggregations.py`):** Materializes `daily_analytics`, `monthly_analytics`, `category_analytics`, `merchant_analytics`, `user_analytics` (pseudonymous), `fraud_analytics`, `fraud_score_distribution`, and `transaction_type_summary`.
- **Data Quality (`data_engineering/quality/`):** Evaluates 8 rules (`MISSING_TRANSACTION_ID`, `MISSING_USER_ID`, `INVALID_OCCURRED_AT`, `INVALID_TRANSACTION_TYPE`, `INVALID_AMOUNT`, `INVALID_CATEGORY`, `INVALID_CURRENCY`, `INVALID_FRAUD_SCORE`), quarantines invalid rows with `rejection_reasons`, and computes `quality_score = (valid_records / max(deduplicated_records, 1)) * 100.0`.
- **Star Schema (`data_engineering/warehouse/schemas/`, Alembic `0003_de_metadata`):** `dw.dim_user` (pseudonymous), `dw.dim_date`, `dw.dim_category`, `dw.dim_merchant`, `dw.fact_transactions`, and `analytics_meta.pipeline_runs` / `analytics_meta.watermarks`.

### Running the Local Data Engineering Pipeline

**Prerequisites:** Python `3.11–3.13` and Java **JDK 17, 21, or 22** (JDK 24+ removed `SecurityManager`, which PySpark/Hadoop requires).

```bash
pip install -r data_engineering/requirements.txt

# 1. Generate synthetic dataset (optional standalone CSV)
python -m data_engineering.scripts.generate_data --records 100000

# 2. Run full Bronze -> Silver -> Gold -> Warehouse pipeline
python -m data_engineering.scripts.run_local_pipeline --records 100000

# 3. Validate & inspect warehouse SQL results
python -m data_engineering.scripts.validate_pipeline
python -m data_engineering.scripts.inspect_results
```

### Azure-Ready Artifacts (Not Deployed)

- **ADLS Gen2 Adapter (`data_engineering/storage/adls_storage.py`):** Uses `DefaultAzureCredential` / Managed Identity and `abfss://` URIs with no hardcoded secrets.
- **Databricks Notebooks & Job (`data_engineering/databricks/`):** `01_bronze_ingestion.py` .. `04_data_quality.py` and `jobs/finmind_etl_job.json` calling reusable `data_engineering` modules.
- **Azure Data Factory (`data_engineering/azure/data_factory/`):** `FinMind_Transaction_ETL` pipeline, linked services, datasets, and disabled daily trigger (`TR_Daily_FinMind_ETL`). Requires manual Azure provisioning (ADLS Gen2, Databricks, ADF, Key Vault, and Self-Hosted Integration Runtime for private PostgreSQL) and explicit approval before incurring compute charges.

### Security, Cost & Troubleshooting

- **Security:**
  - Application-layer tenant isolation filters operational queries by authenticated `user_id`, with PostgreSQL RLS on `agent_transactions` / `agent_budgets` views as defense in depth.
  - Bank consent artifacts are encrypted at rest with AES-256-GCM (HKDF-SHA256 key derived from `SECRET_KEY`).
  - Operational `transactions` are extracted in `SET TRANSACTION READ ONLY` mode (`PostgresExtractor`); `description` PII is excluded and `user_id` is pseudonymized via SHA-256 + `DE_PSEUDONYM_SALT`.
- **Cost:** Local mode and GitHub Actions CI run without Azure. Databricks job clusters and scheduled ADF triggers incur cloud compute charges when enabled.
- **Windows PySpark Note:** `spark_session.py` selects installed JDK 17/21/22 if JDK 24+ is on `PATH` (due to Java `SecurityManager` removal), and `io_utils.py` uses PyArrow for local Parquet I/O when `winutils.exe`/`hadoop.dll` are absent.

---

## Author

**Aryan Dandotiya**: B.Tech, NIT Manipur · [GitHub](https://github.com/aryandevhub)
