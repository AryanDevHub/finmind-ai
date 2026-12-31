# FinMind AI

**Agentic Financial Intelligence, Document Understanding & Explainable Risk Analytics Platform**

FinMind AI is an integrated financial decision-support platform combining **agentic AI with typed tool calling**, **financial RAG and evidence retrieval**, **intelligent document processing**, **deterministic Indian tax computation**, **financial planning and scenario simulation**, **explainable ML fraud risk analytics**, **PySpark Medallion data engineering**, **secure backend engineering**, and a **responsive dual-theme React/TypeScript workspace**.

![CI](https://github.com/AryanDevHub/finmind-ai/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Async-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-336791?logo=postgresql&logoColor=white)
![PySpark](https://img.shields.io/badge/PySpark-Medallion-E25A1C?logo=apachespark&logoColor=white)

> **Not a licensed Chartered Accountant, autonomous financial advisor, commercial fraud prevention service, or production banking platform.**
> No publicly hosted deployment URL is claimed. The local synthetic demonstration runs at `http://127.0.0.1:4173` (Guest Demo Mode — zero account required).

<p align="center">
  <img src="docs/assets/finmind-mobile-overview.png" alt="FinMind AI mobile dark-mode Overview screen in Guest Demo Mode" width="320" />
  <br />
  <sub><em>Verified Guest Demo Mode screenshot (synthetic data, dark theme, mobile viewport — captured from local Vite preview).</em></sub>
</p>

---

## Problem Statement

Most personal finance tools fall into two failure modes: static dashboards that cannot answer multi-step questions, or unconstrained LLM chatbots that invent financial math, miss document evidence, and risk cross-tenant leaks. FinMind AI separates **deterministic computation** (`Decimal` / integer paise), **authorized typed tool execution** (`44` tools + `sqlglot` AST guard + `finmind_agent_ro` read-only DB role), and **grounded LLM reasoning** behind fail-closed safety gates.

---

## Core Capabilities & Honest Scope

| Capability | Implementation | Verified Scope / Limitation |
|---|---|---|
| **Unified Agentic AI** | Custom Python state machine (`backend/agent/`), `44` typed tools, SSE streaming, memory, verifier | `150/150` scripted orchestration; live `gpt-oss-20b` `51/80`; live `gpt-oss-120b` `13/16` raw (`14/16` semantic) paraphrase set; full `120b` 80-prompt run pending |
| **Document Intelligence** | AES-256-GCM `v2:<kid>:`, OWASP upload checks, SHA-256 dedup, reconciliation, review | `57` dev + `32` frozen holdout (`F1=0.976` synthetic); real uploads gated `false`; mature PDF/OCR wheels `BLOCKED` offline |
| **Evidence-Grounded RAG** | `pgvector` HNSW cosine search (`all-MiniLM-L6-v2`) + lexical KB fallback | Cosine ranking live-verified on PG 16 (`pgvector 0.8.7`); `<untrusted_data>` framing on retrieved chunks |
| **Deterministic Tax Engine** | Versioned Python `Decimal` engine (`FY 2024-25` historical, `FY 2025-26` active), Sec `288A`/`288B` | `FY 2026-27` gated `409 Conflict` (`requires_review`); no qualified CA review completed |
| **Financial Planning & Scenarios** | Pure-`Decimal` EMI/amortization, goals, emergency reserves, non-mutating what-if scenarios | No investment-return guarantees, lending, or real transfers |
| **Proactive Insights** | Recurring pattern detection, budget/spending anomalies, deduplicated insights | Advisory decision-support only |
| **Explainable Fraud Detection** | LightGBM → ONNX Runtime, isotonic calibration, native TreeSHAP, Redis velocity, WS alerts | Active V1 `a5c138cbc1af` (simulated data, `auto_block_enabled=False`); V2 candidate remains experimental |
| **Data Engineering** | PySpark Bronze/Silver/Gold Medallion ETL, contracts, quarantine, compound watermarks, DW | Isolated `data_engineering/worker.py` verified; container build blocked locally by host-proxy TLS CA |
| **Security & Privacy** | JWT + rotating HttpOnly refresh cookies, RBAC, CSRF, `X-Request-ID`, redacting JSON logs | `finmind_agent_ro` = `0/33` base tables; app DB owner role (`SEC-09`) & Python scanners open |
| **Financial Workspace** | Dual-theme React 18 + TS + Vite + Tailwind + Recharts + TanStack Query, Guest Demo Mode | `66/66` Vitest; `vite build` `0` warnings; automated `axe-core`/Lighthouse not installed locally |

---

## System Architecture

```mermaid
flowchart TB
  UI["React 18 + TypeScript + Vite (Dual Theme + Guest Demo)"] -->|HTTP / SSE| Nginx["nginx / Reverse Proxy"]
  UI -.->|WS ticket auth| Alerts["FastAPI WebSocket Alerts"]
  Nginx --> API["FastAPI Backend"]
  API --> Agent["Unified Agent (44 Typed Tools + Verifier)"]
  Agent -->|optional live| Groq["Groq LLM API"]
  Agent --> Fin["Deterministic Tax & Planning Engines (Decimal)"]
  Agent --> Docs["Encrypted Doc Vault (AES-256-GCM v2:<kid>:)"]
  API --> ONNX["ONNX LightGBM + TreeSHAP (V1 Active)"]
  API --> PG[("PostgreSQL 16 + pgvector")]
  API --> RO["finmind_agent_ro (0/33 base tables, views only)"]
  RO --> PG
  API --> Redis[("Redis 7 (Sessions, Velocity, Pub/Sub, Queues)")]
  Redis --> CW["celery_worker (-Q celery)"]
  Redis --> DEW["de_worker (-Q data_engineering, PySpark — container build blocked locally)"]
```

Detailed subsystem diagrams (agent, document pipeline, knowledge retrieval, tax/planning, ML lifecycle, Medallion ETL, auth/RBAC, deployment profiles) live in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Agent Architecture & Design Rationale

**Execution flow:** `User request → Hard pre-LLM policy gate → Intent router → Domain-aware tool selection → Bounded execution → Evidence & numerical verification → Grounded response → SSE streaming`

- **Why separate LLM reasoning from deterministic computation:** LLMs handle ambiguous phrasing, decomposition, and explanation; statutory tax math, EMI schedules, and ledger aggregations run strictly in tested Python `Decimal` / SQL code.
- **Why a custom typed state machine instead of LangGraph:** Zero extra framework overhead, deterministic `fast_path` execution (`0` LLM tokens, `<40ms`), strict Pydantic input schemas (`FORBIDDEN_MODEL_ARG_KEYS`), explicit wall-clock/token budgets, cancellation hooks, and straightforward offline testing. See [ADR-0005](docs/DECISIONS/0005-unified-agent-architecture.md).

---

## Verified Engineering Highlights & Benchmarks

| Domain | Verified Result | Methodology & Artifact |
|---|---|---|
| **Agent Tool-Schema Optimization** | Tax schemas **`37,063 → 18,032` chars (`-51.3%`)**; full 44-tool registry **`60,483 → 41,755` chars (`-31.0%`)**; non-tax queries **`-72%` to `-86%`** | Flattened nested `TaxProfileInput` + exact `run_sql_query` view schema + domain filter ([PERFORMANCE.md](docs/PERFORMANCE.md)) |
| **Live Agent Evaluation** | `gpt-oss-20b` baseline: **`51/80 (63.75%)`**; `gpt-oss-120b` initial slice: **`12/14`**; unseen `120b` paraphrase set: **`13/16` raw (`14/16` semantic)**, `6/6` security blocked `<1ms` | Separate from **`150/150` scripted orchestration**; full optimized 80-prompt `120b` run pending ([AGENT_EVALUATION.md](docs/AGENT_EVALUATION.md)) |
| **IEEE-CIS Real-Data ML (`590,540` rows)** | **`PR-AUC 0.2067 → 0.4732` (`2.29x` / `+128.9%` relative)**, **`ROC-AUC ~0.826 → 0.8754`** | Fixed LightGBM `first_metric_only=True` on chronological split. *Real-data benchmark — NOT deployed UPI accuracy.* ([ML_EXPERIMENTS.md](docs/ML_EXPERIMENTS.md)) |
| **Synthetic Fraud Candidate (V2)** | 29-feature `PR-AUC 0.6824`, `ROC-AUC 0.9303` | **`EXPERIMENTAL (NOT PROMOTED)`** pending Redis Lua parity; V1 `a5c138cbc1af` stays active ([MODEL_CARD.md](docs/MODEL_CARD.md)) |
| **Synthetic Document Extraction** | Holdout **`F1 = 0.976`** (`32` unseen synthetic docs; `57` dev corpus) | Synthetic layouts only; mature PDF parsing & scanned OCR remain `BLOCKED` offline ([DOCUMENT_INTELLIGENCE.md](docs/DOCUMENT_INTELLIGENCE.md)) |
| **PostgreSQL / Redis Integration** | **`105 / 105`** live tests (single clean run, `112.68s`), **`9` migrations**, **`0/33`** base tables to `finmind_agent_ro` | Isolated `finmind_test` (PG `16.15` + `pgvector 0.8.7`) & Redis `7` (`db15`); app DB untouched at `0002` ([INTEGRATION_TESTING.md](docs/INTEGRATION_TESTING.md)) |
| **Data Transformation Benchmarks** | Pandas: **`100k` in `0.166s`**, **`1M` in `1.797s`** (`0 paise diff`); SQLite load: **`6.208s`** (`100k`); historical local PySpark: **`~100.5k` rows in `128.45s`** | Single-node benchmarks — NOT `1M`-row end-to-end Spark ([DATA_ENGINEERING_BENCHMARKS.md](docs/DATA_ENGINEERING_BENCHMARKS.md)) |
| **Frontend Entry Bundle** | Entry chunk **`1,064.35 → 156.24 kB` (`-85.3%`)**; `66/66` Vitest, `0` warnings | `vendor-charts` (`434.46 kB` / `115.18 kB` gzip) loads separately — **NOT** an `85.3%` page-load gain ([FRONTEND_PERFORMANCE.md](docs/FRONTEND_PERFORMANCE.md)) |

---

## Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts, Framer Motion
- **Backend:** FastAPI (async), SQLAlchemy 2.0, Alembic, Pydantic v2, Celery + Beat
- **Applied AI:** Groq API (`openai/gpt-oss-120b` / `20b`), custom typed orchestration, `sqlglot`, `sentence-transformers` (`all-MiniLM-L6-v2`)
- **Machine Learning:** LightGBM, ONNX Runtime, scikit-learn (isotonic calibration), native TreeSHAP
- **Data Engineering:** PySpark, Pandas, Parquet, SQLite DW (local), OpenLineage-compatible JSONL
- **Storage & Infra:** PostgreSQL 16 + `pgvector 0.8.7`, Redis 7, Docker Compose, nginx, GitHub Actions
- **Testing & Security:** pytest, Vitest, Testing Library, PyJWT, bcrypt, AES-256-GCM (`cryptography`), `npm audit`
- *Optional / Not Deployed:* Azure ADLS Gen2 / Data Factory / Databricks templates (`data_engineering/azure/`, `databricks/`).

---

## Local Setup (Windows PowerShell)

```powershell
# 1. Clone & configure environment (generates two DISTINCT 64-hex keys)
git clone https://github.com/AryanDevHub/finmind-ai.git
Set-Location finmind-ai
Copy-Item .env.example .env
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"  # SECRET_KEY
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"  # ENCRYPTION_KEY

# 2. Start PostgreSQL 16 (pgvector) & Redis 7
docker compose up -d postgres redis

# 3. Migrate an isolated test DB (never overwrite existing app data without backup!)
$env:DATABASE_URL="postgresql://finmind:finmind_dev_password@127.0.0.1:5432/finmind_test"
.\venv\Scripts\alembic.exe upgrade head

# 4. Run Backend API (Terminal 1) & Frontend Guest Demo (Terminal 2)
.\venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000
npm --prefix web ci; npm --prefix web run dev
# Or built preview at http://127.0.0.1:4173:
npm --prefix web run build
Set-Location web; npx vite preview --host 127.0.0.1 --port 4173 --strictPort

# 5. Optional isolated Celery workers
.\venv\Scripts\celery.exe -A backend.celery_app worker -Q celery --loglevel=info --pool=solo
.\venv\Scripts\celery.exe -A data_engineering.worker worker -Q data_engineering --loglevel=info --pool=solo
```

Full backup/restore rehearsal (existing `finmind` DB at `0002_bank_sync_rls`), Docker proxy TLS notes, and troubleshooting: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

---

## Demo & Release Profiles

| Profile | Readiness | Access |
|---|---|---|
| **1. Public Synthetic Demo (Profile A)** | **`CONDITIONAL GO`** | Local `http://127.0.0.1:4173` (Guest Demo Mode; synthetic data only; **no hosted public URL**) |
| **2. Local Developer Application (Profile B)** | **`PARTIALLY VERIFIED`** | PG 16 + Redis 7 live-verified; `docker build` blocked behind host-proxy TLS CA |
| **3. Authenticated Private-Data App (Profile C)** | **`NO-GO`** | All 4 safety gates default `false` pending blockers below |

**Default safety gates (`false`):** `AGENT_V2_PRIVATE_DATA_ENABLED`, `DOCS_REAL_UPLOADS_ENABLED`, `DOCUMENT_EXTERNAL_LLM_ENABLED`, `DE_EXECUTION_ENABLED`.

---

## Security & Limitations

- **Never claims** SOC 2, PCI DSS, bank-grade security, zero vulnerabilities, or production financial compliance.
- **Zero irreversible financial actions:** Payments, UPI blocking, trading, loans, and ITR e-filings are disabled or strictly simulated.
- **Open items:** App DB role `finmind` is table owner (`SEC-09`, non-`FORCE` RLS — `finmind_agent_ro` itself IS locked to `0/33` base tables); full optimized 80-prompt `120b` run pending; `FY 2026-27` tax package requires authoritative review; mature PDF/OCR, `bandit`, `pip-audit`, `gitleaks`, `playwright`, `axe-core`, and container rebuilds behind host-proxy TLS remain blocked locally.

---

## Repository Structure

```text
backend/            FastAPI API, auth, SQL guard, agent/, documents/, financial/, risk_router.py
alembic/versions/   9 PostgreSQL migrations (0001 → 0009)
ml_models/          LightGBM/ONNX scorer, calibrator, TreeSHAP, registry, IEEE-CIS trainer
data_engineering/   PySpark Medallion ETL, contracts, watermarks, reconciliation, worker.py
web/                React + TypeScript + Vite dual-theme workspace + Vitest tests
benchmarks/         Frozen live-agent holdout (80), paraphrase set (16), JSON reports
tests/              Backend unit & live PG/Redis integration test suites
docs/               Architecture, ADRs, phase reports (0–10 + 9.1), security & portfolio guides
```

---

## Documentation Index

- **Architecture:** [ARCHITECTURE.md](docs/ARCHITECTURE.md) · [DECISIONS/](docs/DECISIONS/) (`ADR-0001`–`0010`) · [V2_ROADMAP.md](docs/V2_ROADMAP.md)
- **AI Agent:** [AGENT_ARCHITECTURE.md](docs/AGENT_ARCHITECTURE.md) · [AGENT_TOOL_REGISTRY.md](docs/AGENT_TOOL_REGISTRY.md) · [AGENT_EVALUATION.md](docs/AGENT_EVALUATION.md) · [AGENT_SECURITY.md](docs/AGENT_SECURITY.md)
- **Documents & RAG:** [DOCUMENT_INTELLIGENCE.md](docs/DOCUMENT_INTELLIGENCE.md) · [FINANCIAL_KNOWLEDGE_BASE.md](docs/FINANCIAL_KNOWLEDGE_BASE.md)
- **Tax & Planning:** [TAX_ENGINE.md](docs/TAX_ENGINE.md) · [FINANCIAL_PLANNING.md](docs/FINANCIAL_PLANNING.md) · [PROACTIVE_INTELLIGENCE.md](docs/PROACTIVE_INTELLIGENCE.md)
- **ML & MLOps:** [MODEL_CARD.md](docs/MODEL_CARD.md) · [DATA_CARD.md](docs/DATA_CARD.md) · [FRAUD_DETECTION.md](docs/FRAUD_DETECTION.md) · [ML_EXPERIMENTS.md](docs/ML_EXPERIMENTS.md) · [ML_MONITORING.md](docs/ML_MONITORING.md)
- **Data Engineering:** [DATA_ENGINEERING.md](docs/DATA_ENGINEERING.md) · [DATA_WAREHOUSE.md](docs/DATA_WAREHOUSE.md) · [DATA_QUALITY.md](docs/DATA_QUALITY.md) · [DATA_LINEAGE.md](docs/DATA_LINEAGE.md) · [PIPELINE_OPERATIONS.md](docs/PIPELINE_OPERATIONS.md) · [DATA_ENGINEERING_BENCHMARKS.md](docs/DATA_ENGINEERING_BENCHMARKS.md)
- **Security:** [SECURITY.md](docs/SECURITY.md) · [SECURITY_VALIDATION.md](docs/SECURITY_VALIDATION.md) · [THREAT_MODEL.md](docs/THREAT_MODEL.md)
- **Evaluation & Ops:** [EVALUATION.md](docs/EVALUATION.md) · [INTEGRATION_TESTING.md](docs/INTEGRATION_TESTING.md) · [PERFORMANCE.md](docs/PERFORMANCE.md) · [OBSERVABILITY.md](docs/OBSERVABILITY.md) · [RELEASE_READINESS.md](docs/RELEASE_READINESS.md) · [RELEASE_EVIDENCE.md](docs/RELEASE_EVIDENCE.md) · [IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md)
- **Frontend & UX:** [DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) · [UX_AUDIT.md](docs/UX_AUDIT.md) · [ACCESSIBILITY.md](docs/ACCESSIBILITY.md) · [FRONTEND_PERFORMANCE.md](docs/FRONTEND_PERFORMANCE.md) · [PRODUCT_WORKFLOWS.md](docs/PRODUCT_WORKFLOWS.md)
- **Deployment:** [DEPLOYMENT.md](docs/DEPLOYMENT.md) · [CHANGELOG.md](CHANGELOG.md)
- **Portfolio & Interviews:** [TECHNICAL_CASE_STUDY.md](docs/TECHNICAL_CASE_STUDY.md) · [DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) · [RESUME_PROJECT_BULLETS.md](docs/RESUME_PROJECT_BULLETS.md) · [INTERVIEW_GUIDE.md](docs/INTERVIEW_GUIDE.md)

---

## License & Acknowledgements

No `LICENSE` file is currently committed in the repository root; please contact the repository owner regarding licensing terms before redistribution. External IEEE-CIS benchmark data comes from Kaggle under its competition terms and is **not** redistributed (`data/` is gitignored). Built with open-source libraries including FastAPI, React, PostgreSQL/`pgvector`, LightGBM, ONNX Runtime, `sqlglot`, and PySpark.
