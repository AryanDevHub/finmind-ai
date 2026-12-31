# FinMind AI V2 — System Architecture & Diagrams (Phase 10)

> Last verified against source code: **2026-12-31 (Phase 10, base commit `ef65dff`)**
> Note: Optional Azure templates (`data_engineering/azure/`, `databricks/`, `adls_storage.py`) are **NOT deployed**.

## 1. Overall Application Architecture

```mermaid
flowchart TB
  subgraph Client["Browser (web/ — React 18 + TypeScript + Vite)"]
    UI["Dual-Theme UI (Overview, Activity, AI Intel, Budgets, Planning, Tax/Docs, Admin Data Ops)"]
    Guest["Isolated Guest Demo Mode (synthetic data, zero account)"]
  end

  subgraph Edge["Edge / Proxy"]
    Nginx["nginx (web/nginx.conf)"]
  end

  subgraph App["FastAPI Backend (backend/main.py)"]
    Auth["Auth & RBAC (JWT 15m, Rotating Refresh Cookie, CSRF, require_admin)"]
    Tx["Transactions, Budgets & Analytics"]
    Agent["Unified Agent (/api/agent/*, 44 Tools, SSE)"]
    Docs["Document Vault (/api/documents/*, AES-256-GCM v2:<kid>:)"]
    Fin["Tax & Planning (/api/financial/*, /api/planning/*, Decimal)"]
    Risk["Risk & ML Lifecycle (/api/risk/*, ONNX + TreeSHAP)"]
    DEApi["Data Ops API (/api/data-engineering/*, 12 Admin Routes)"]
    WS["WebSocket AlertHub (/api/ws/alerts, one-time ticket)"]
  end

  subgraph Data["Core Infrastructure"]
    PG[("PostgreSQL 16.15 + pgvector 0.8.7")]
    Redis[("Redis 7 (Blacklist, Velocity, Pub/Sub, Queues)")]
    Store[("Encrypted Local Vault (outside web root)")]
  end

  subgraph Workers["Background Workers (Isolated Queues)"]
    CW["celery_worker (-Q celery: embeddings, budgets, forecasts, AA sync)"]
    DEW["de_worker (-Q data_engineering: data_engineering/worker.py + PySpark)"]
  end

  Groq["Groq API (optional live LLM)"]
  Setu["Setu AA Sandbox (HMAC webhooks)"]

  UI --> Nginx
  Nginx --> App
  UI -.-> WS
  Guest -.-> UI
  Agent --> Groq
  App --> PG
  App --> Redis
  Docs --> Store
  Tx --> Setu
  Redis --> CW
  Redis --> DEW
  CW --> PG
  DEW --> PG
```

## 2. Unified Agent Orchestration & Typed Tools (`backend/agent/`)

```mermaid
flowchart LR
  Req["User Query"] --> Pol["Hard Pre-LLM Policy Gate (policies.py)"]
  Pol -->|Blocked| Ref["refused (prompt_injection / cross_tenant / prohibited_action)"]
  Pol -->|Allowed| Router["classify_and_route (router.py)"]
  Router -->|Unambiguous| FP["fast_path (0 LLM calls, deterministic prose+table)"]
  Router -->|Multi-intent| CW["complex_workflow (parallel read subtasks)"]
  Router -->|Missing FY| Clar["clarification_required"]
  Router -->|Ambiguous / Open| Filter["_select_tool_names_for_decision (-72% to -86% non-tax chars)"]
  Filter --> LLM["Groq ModelProvider (bounded loop + timeout/token budget)"]
  LLM --> Reg["ToolRegistry (44 Pydantic Tools, FORBIDDEN_MODEL_ARG_KEYS)"]
  Reg --> Wrap["wrap_untrusted_context (<untrusted_data>)"]
  Wrap --> LLM
  FP --> Ver["verify_agent_response (verifier.py)"]
  CW --> Ver
  LLM --> Ver
  Ver --> SSE["SSE Stream + Contract Persistence"]
```

## 3. Document Ingestion & Evidence Pipeline (`backend/documents/`)

```mermaid
flowchart LR
  Up["Upload Request"] --> Gate["DOCS_REAL_UPLOADS_ENABLED Gate (default false)"]
  Gate --> Val["OWASP Validation (ext, MIME, magic bytes, size, pages, active JS block)"]
  Val --> Dedup["Tenant-Scoped SHA-256 Deduplication"]
  Dedup --> Enc["AES-256-GCM v2:<kid>: Encrypted Local Storage"]
  Enc --> Parse["Digital Parser Adapter (pypdf/pdfplumber optional; OCR explicit error if absent)"]
  Parse --> Fact["Structured Facts + Page/Quote Provenance"]
  Fact --> Rec["Reconciliation Engine (Form 16 vs 26AS / AIS)"]
  Rec --> Rev["Human Verification & Confirmation (REVIEW_REQUIRED)"]
```

## 4. Deterministic Tax & Planning Pipeline (`backend/financial/`)

```mermaid
flowchart LR
  In["Verified Facts / User Inputs"] --> FYGate{"FY Package Status?"}
  FYGate -->|FY 2026-27 draft| Block["409 Conflict (requires_review)"]
  FYGate -->|FY 2024-25 / FY 2025-26| Calc["Pure-Decimal Engine (Sec 288A/288B, slabs, 87A rebate, deductions)"]
  Calc --> Cmp["Old vs New Regime Comparison"]
  Calc --> Plan["Planning Engine (EMI/amortization, goals, reserve, scenarios)"]
  Cmp --> Audit["Auditable Calculation Record + OWASP-safe CSV Export"]
  Plan --> Audit
```

## 5. ML Training & Serving Lifecycle (`ml_models/`)

```mermaid
flowchart LR
  subgraph TrackA["Track A: Real-Data Benchmark (Offline Only)"]
    IEEE["IEEE-CIS 590,540 rows (chronological 70/15/15)"] --> TrainA["train_ieee.py (first_metric_only=True)"]
    TrainA --> MetA["best_iter=305, PR-AUC 0.4732 (2.29x vs broken 0.2067)"]
  end

  subgraph TrackB["Track B: In-App Serving (Simulated Data)"]
    Sim["Simulated Behavioral Dataset"] --> TrainB["LightGBM + Isotonic Calibration"]
    TrainB --> Reg["SHA-256 Manifest Registry (v1 a5c138cbc1af active)"]
    Reg --> ONNX["ONNX Runtime + Native TreeSHAP (auto_block_enabled=False)"]
    V2["V2 29-feat Candidate (PR-AUC 0.6824)"] -.->|Blocked: Redis Lua parity| Reg
  end

  ONNX --> API["POST /transaction/add (p50=36.46ms) + Redis Velocity + WS Alert"]
```

## 6. Data Engineering Medallion Pipeline (`data_engineering/`)

```mermaid
flowchart LR
  Src["PostgreSQL OLTP (READ ONLY, amount::text, PII excluded)"] --> B["Bronze (append-only Parquet)"]
  B --> S["Silver (UTC, SOURCE/SILVER contracts, quarantine)"]
  S --> G["Gold (8 analytical aggregate tables)"]
  G --> DW["Star Schema DW (dw.fact_transactions, amount_paise INTEGER)"]
  DW --> Rec["Exact-Paise Reconciliation (0 paise diff)"]
  S --> Lin["OpenLineage-Compatible JSONL"]
  B --> WM["Monotonic Compound Watermark"]
```

## 7. Authentication, Authorization & Tenant Isolation Boundaries

```mermaid
flowchart TB
  User["Standard User"] -->|15m JWT + HttpOnly Refresh Cookie| FastAPI["FastAPI (WHERE user_id = auth_user)"]
  Admin["Admin User (DB role='admin')"] -->|Fresh DB require_admin| DE["/api/data-engineering/* & /api/risk/admin/*"]
  User -.->|403 Forbidden| DE
  FastAPI -->|agent_readonly_session| RO["finmind_agent_ro (READ ONLY, 3s timeout, 0/33 base tables)"]
  RO -->|SELECT views only| Views["agent_transactions / agent_budgets (app.current_user_id GUC)"]
  Note["Open gap SEC-09: FastAPI owner role exempt from non-FORCE RLS"] -.-> PG[("PostgreSQL 16")]
```

## 8. Deployment Topology (Local Implemented vs Optional Cloud Templates)

```mermaid
flowchart TB
  subgraph Impl["Implemented Local Topology (docker-compose.yml)"]
    Web["web / frontend (Vite / nginx)"]
    Api["backend (FastAPI, lean image)"]
    CWorker["celery_worker (-Q celery)"]
    DEWorker["de_worker (-Q data_engineering, profile: data-engineering)"]
    PG2[("postgres (pgvector:pg16)")]
    Red2[("redis:7-alpine")]
    Web --> Api
    Api --> PG2
    Api --> Red2
    CWorker --> Red2
    DEWorker --> Red2
  end

  subgraph Future["Optional Templates ONLY (NOT Deployed / Zero Cloud Charges)"]
    Az["Azure ADLS Gen2 / Data Factory / Databricks"]
  end

  DEWorker -.->|Template adapter only| Az
```

## 9. Alembic Migration History (`0001` → `0009`)

1. `0001_initial_schema` — `users`, `transactions` (`vector(384)` HNSW), `budgets`, `refresh_tokens`, `finmind_agent_ro`, `agent_*` views.
2. `0002_bank_sync_and_rls` — `bank_connections`, `bank_txn_hash`, RLS on `transactions`/`budgets`. *(Phase 9 fix: `DROP VIEW IF EXISTS` on `downgrade()`.)*
3. `0003_de_metadata` — `analytics_meta.*` & `dw.*` star schema.
4. `0004_phase1_security` — `users.role`, `audit_logs`, security hardening columns.
5. `0005_phase2_documents` — encrypted document vault & structured facts/evidence tables.
6. `0006_phase3_tax_engine` — tax calculation records & versioned knowledge base (`REVOKE ALL` from `finmind_agent_ro`).
7. `0007_phase4_agent` — `agent_conversations`, messages, runs, feedback (`REVOKE ALL` from `finmind_agent_ro`).
8. `0008_phase5_planning` — 6 planning tables (`REVOKE ALL` from `finmind_agent_ro`).
9. `0009_phase6_ml_lifecycle` — `risk_alert_feedback`, `ml_model_registry`, `ml_drift_reports` (`REVOKE ALL` from `finmind_agent_ro`).
