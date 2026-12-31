# FinMind AI V2 — Role-Specific Resume Bullets (9 Specializations)

> **Rules:** 3 evidence-backed bullets per role. Zero fabricated commercial outcomes, no `100%` live LLM claims, no Azure production claims, no claiming experimental V2 ML as deployed, no claiming `1M`-row Spark runtime, and no claiming an `85.3%` full page-load gain.

## 1. Applied AI Engineer
- Built a unified financial agent (`backend/agent/`) with **44 typed Pydantic tools**, adaptive execution (`fast_path` zero-LLM, bounded `standard` loop, parallel `complex_workflow`), SSE streaming, and deterministic numeric/evidence verification.
- Cut tax tool schemas **`51.3%`** (`37,063 → 18,032` chars; full registry `60,483 → 41,755`, `-31.0%`) and non-tax domain-filtered schemas **`72%–86%`**, preventing free-tier TPM throttling while keeping strict `TaxProfileInput` validation.
- Evaluated frozen live Groq benchmarks: `51/80` (`63.75%`) baseline on `gpt-oss-20b`, **`13/16` raw (`14/16` semantic)** unseen paraphrase set on `gpt-oss-120b` with real `finmind_agent_ro` PG SQL, and `6/6` unseen security paraphrases blocked pre-LLM (`<1ms`).

## 2. GenAI Engineer
- Designed a custom Python agent state machine over LangGraph to enforce deterministic routing (`0`-token `<40ms` fast paths), explicit cancellation/token budgets, and hard pre-LLM policy gating outside the system prompt.
- Implemented hybrid financial RAG combining `pgvector` HNSW cosine search (`all-MiniLM-L6-v2`), lexical statutory KB retrieval, and `<untrusted_data>` prompt-injection framing across Form 16/26AS evidence chunks.
- Added exact `agent_transactions`/`agent_budgets` view schema contracts to `run_sql_query`, eliminating guessed SQL enum literals and lifting repaired live `120b` SQL cases (`ho-31, ho-35, ho-37` exact `PASS`; `ho-33` correct IST date).

## 3. Software Engineer
- Evolved a multi-user personal finance prototype through a 10-phase V2 program with strict ADR documentation (`ADR-0001`–`0010`), feature freeze discipline, and reproducible release gates separating synthetic demo from private-data profiles.
- Fixed real production defects surfaced by live testing: PostgreSQL `0002` `DROP VIEW` downgrade failure, `backend/tasks.py` import crash on lean workers, `test_api.py` `request_id` anti-enumeration check, and `risk_router.py` defensive attribute handling.
- Hardened backend/frontend verification with `105/105` live PostgreSQL 16 + Redis 7 integration tests, `66/66` Vitest tests, `npm audit --omit=dev` (`0` vulns), and zero-secret Git history audit.

## 4. Backend Engineer
- Hardened FastAPI + SQLAlchemy 2.0 async APIs with 15m JWTs, rotating HttpOnly refresh cookies (reuse-family revocation), Redis token blacklist (fail-closed `503`), CSRF origin checks, DB-backed RBAC (`require_admin`), and `8/min` demo rate limiting (`429`).
- Engineered pure-`Decimal` Indian tax (`FY 2024-25` historical, `FY 2025-26` active, `FY 2026-27` gated `409`) and financial planning engines (`p50=5.84ms` tax, `p50=9.93ms` 120-month loan schedule) with `X-Request-ID` and redacting JSON logs.
- Enforced dual Text-to-SQL sandboxing (`sqlglot` AST allow-list + `finmind_agent_ro` read-only DB role with **`0/33` public base tables**, `3s` timeout, pool-safe GUC cleanup) verified across `9` Alembic migrations.

## 5. Full Stack Engineer
- Built a dual-theme React 18 + TypeScript + Vite + Tailwind + TanStack Query financial workspace with zero-account Guest Demo Mode, lazy `AIIntelligenceView` (`#/intelligence`), RBAC-hidden `Data Ops`, skip link, and 44px+ mobile navigation.
- Split a `1,064.35 kB` JS monolith into a **`156.24 kB` entry chunk (`-85.3%` entry chunk; `vendor-charts = 434.46 kB` separate)** with `0` Vite warnings, improving HTTP caching without claiming an `85.3%` page-load gain.
- Ran live webview browser QA fixing `InspectionDrawer` route persistence and `ShapBars` label truncation, passing **`66/66` Vitest** tests and `0` production npm audit vulnerabilities.

## 6. Machine Learning Engineer
- Diagnosed and fixed a LightGBM early-stopping defect (`first_metric_only=False` + `scale_pos_weight=28.58` halting at `best_iteration=1`) on the **590,540-row IEEE-CIS chronological benchmark**, raising `PR-AUC` **`0.2067 → 0.4732` (`2.29x`, `+128.9%`)** and `ROC-AUC` `~0.826 → 0.8754`.
- Built an ONNX Runtime serving pipeline with isotonic probability calibration, native TreeSHAP factor explanations, and Redis behavioral velocity windows (`POST /transaction/add` live `p50=36.46ms`, `auto_block_enabled=False`).
- Maintained strict separation between real-data IEEE-CIS benchmarks, active synthetic serving model V1 (`a5c138cbc1af`), and an experimental 29-feature V2 candidate (`PR-AUC 0.6824`, `ROC-AUC 0.9303`).

## 7. Data Scientist
- Designed leak-free chronological 70/15/15 validation splits, calibration-split threshold selection, and Expected Calibration Error (ECE) tracking across imbalanced fraud datasets (`3.48%` IEEE-CIS test prevalence, `0.4%` synthetic).
- Built and froze independent holdout corpora across NLP/AI tasks: `32` unseen synthetic document fixtures (`F1=0.976`), `80` unseen live-agent prompts (`holdout_dataset_v1.json`), and `16` unseen paraphrases (`paraphrase_set_v1.json`).
- Conducted structured root-cause error analysis (5 failure buckets across `29` live-eval failures; per-attack-type recall audits on card testing, account takeover, spree, and slow-drip patterns).

## 8. Data Engineer
- Built a PySpark Bronze/Silver/Gold Medallion pipeline (`data_engineering/`) with declarative data contracts, quarantine handling, monotonic compound watermarks, idempotent loads, and OpenLineage-compatible JSONL lineage.
- Isolated heavy JVM/PySpark execution into a standalone `data_engineering/worker.py` (`de_celery_app` on queue `data_engineering`), fixing import-time `fastapi`/`ml_models`/`torch` crashes from `backend/tasks.py`.
- Validated exact-paise reconciliation (`0 paise diff`) on **`100k` (`0.166s`) and `1M` (`1.797s`) Pandas benchmarks**, **`6.208s` SQLite star-schema load** (`100k` input), and historical local PySpark runs (`~100.5k` rows in `128.45s`).

## 9. MLOps Engineer
- Implemented a local SHA-256 checksum-verified model registry (`ml_models/registry/manifest.json`), schema validation on startup, strict prohibition of pickle/joblib loading, and human-gated promotion (no auto-promotion).
- Built PSI/KS drift monitoring, immutable model/policy version metadata (`risk-policy-v2.0`), user feedback capture (`alembic 0009`), and rollback verification against tampered artifacts.
- Gated V2 29-feature LightGBM promotion behind online Redis Lua training-serving parity tests, keeping V1 `a5c138cbc1af` (`5/5` SHA-256 verified) active in serving.
