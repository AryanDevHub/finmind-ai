# FinMind AI V2 — Technical Case Study

> **Scope:** Evolutionary engineering program transforming a full-stack personal finance prototype into an evidence-grounded, auditable financial intelligence platform (Phases 0–10, 2026-12-31).
> **Honesty notice:** Zero fabricated users, revenue, cost savings, or commercial outcomes. All metrics trace directly to reports indexed in [RELEASE_EVIDENCE.md](RELEASE_EVIDENCE.md).

## 1. Starting Point & Original Limitations

In Phase 0, FinMind already had a strong stack (React/TypeScript, FastAPI, PostgreSQL/pgvector, Redis, Celery, LightGBM/ONNX, PySpark Medallion ETL), but independent code inspection exposed critical production gaps:
- Hardcoded prototype values and client-side tax/document logic (`caAdvisor.ts`, `taxEngine.ts`, `docVault.ts`).
- Legacy AI advisor limited to 2 tools with no deterministic verifier, SSE streaming, or multi-step workflow engine.
- `users` had no RBAC role enforcement on `/api/data-engineering/*`, and `backend/tasks.py` crashed lean DE workers via top-level `ml_models`/`fastapi`/`torch` imports.
- IEEE-CIS LightGBM benchmark stopped at `best_iteration=1` across all 3 configurations (`PR-AUC 0.2067`).
- Frontend main JS bundle exceeded `1,064 kB` (`>500 kB` chunk warning).
- Local DB/Redis integration tests were blocked offline (`32` errored in `test_agent.py`).

## 2. Key Architectural Decisions & Engineering Fixes

### A. Evidence-Grounded Unified Agent (`ADR-0005`, `ADR-0010`)
- **Decision:** Build a typed, explicit Python state machine (`backend/agent/`) instead of adopting LangGraph or PydanticAI.
- **Why:** Deterministic routing for unambiguous queries (`fast_path` zero-LLM), strict Pydantic input validation on `44` tools, hard pre-LLM policy gating outside the model prompt, explicit cancellation/token budgets, and zero extra framework dependencies.
- **Live eval lesson (Phase 9):** Running the frozen 80-prompt holdout against live Groq API exposed two real engineering issues impossible to catch with mocks:
  1. **Schema bloat:** 6 tax-calculation schemas accounted for `35,666 / 60,483` chars (`59%`), causing free-tier TPM throttling. Adding `_select_tool_names_for_decision()` cut non-tax prompt payloads `-72%` to `-86%` and dropped live `ho-01` latency from `3.5s → 1.42s`.
  2. **Pre-LLM policy phrasing gaps:** 6 adversarial prompts (`ho-66, 68, 70, 71, 73, 74`) bypassed the initial regex filter (failing closed on provider errors with `0` leaked secrets). Tightening `backend/agent/policies.py` closed all 6 bypasses without regressing benign queries.
- **Trade-off accepted:** `openai/gpt-oss-20b` achieved `51/80 (63.75%)` vs `12/14 (85.7%)` for `120b` on `ho-01`–`14`. Rather than hiding failures or weakening the dataset, the private-data gate remains `false`.

### B. Deterministic Financial Computation (`ADR-0004`, `ADR-0006`)
- Moved all tax, regime comparison, deduction eligibility, EMI/amortization, emergency reserve, goal, and scenario calculations to pure-`Decimal` backend engines (`backend/financial/`).
- `FY 2026-27` rules are explicitly gated as `requires_review` (`409 Conflict`). LLMs never perform authoritative arithmetic.

### C. LightGBM `best_iteration=1` Root Cause (`ADR-0007`)
- **Symptom:** All 3 IEEE-CIS LightGBM runs stopped at iteration `1`.
- **Root cause:** `first_metric_only=False` combined with `scale_pos_weight=28.58` caused unweighted `binary_logloss` to rise (`0.15116 → 0.17173`) immediately after round 1 even while Average Precision climbed (`0.335 → 0.414`).
- **Fix:** Switched to `first_metric_only=True` with proper unweighted comparison on real `590,540`-row IEEE-CIS data (`train_transaction.csv`): `best_iter=305`, **`PR-AUC 0.2067 → 0.4732` (`2.29x` / `+128.9%` relative, `ROC-AUC 0.8754`)**.
- **Discipline:** Retained the existing V1 serving model (`a5c138cbc1af`) rather than auto-promoting the 29-feature V2 synthetic candidate (`PR-AUC 0.6824`), because Redis online Lua parity for V2 features is not yet verified.

### D. Real PostgreSQL Downgrade Defect & Least-Privilege Isolation (`ADR-0002`, `ADR-0010`)
- Live PostgreSQL `16.15` migration testing immediately caught a defect invisible to offline SQLite/DDL checks: `0002_bank_sync_and_rls.py` failed on `downgrade()` with `InvalidTableDefinitionError` when dropping `source` via `CREATE OR REPLACE VIEW`. Fixed with `DROP VIEW IF EXISTS` + `CREATE VIEW` + re-`GRANT SELECT`.
- Audited `finmind_agent_ro`: `rolsuper=f`, `rolcanlogin=f`, `rolbypassrls=f`, **`0 / 33` public base tables**, `0` warehouse tables, `SELECT`-only on scoped views.
- Honestly documented `SEC-09`: the primary FastAPI DB role `finmind` is still the table owner (exempt from non-`FORCE` RLS), keeping Profile C `NO-GO`.

### E. Data Engineering Worker Boundary (`ADR-0008`)
- AST inspection showed `backend/tasks.py` imported `lightgbm`/`onnxruntime`, `fastapi`, and `sentence_transformers`/`torch` at module import time — crashing lean DE workers.
- Built standalone `data_engineering/worker.py` (`de_celery_app` on queue `data_engineering`), verified `0` forbidden imports in a clean subprocess, fixed a Windows SQLite connection leak, and validated `100k`/`1M` exact-paise Pandas benchmarks (`0 paise diff`).

### F. Frontend Code-Splitting & Live Browser QA (`ADR-0009`)
- Route-level `React.lazy` + vendor `manualChunks` split the `1,064.35 kB` monolith into a `156.24 kB` entry chunk (`46.10 kB` gzip) plus cacheable vendors (`vendor-charts = 434.46 kB` / `115.18 kB` gzip) and lazy workspaces (`AIIntelligenceView`, `TaxCaView`, `InsightsView`, admin-only `DataEngineeringDashboard`). We explicitly do **not** claim an 85.3% full page-load gain.
- Built-in webview browser QA caught two real UI defects missed by `jsdom`: `InspectionDrawer` staying open across route switches and truncated feature labels in `ShapBars.tsx`. Both were fixed and re-verified (`final_step_36.png`).

## 3. Remaining Honest Limitations

- Host-proxy TLS (`x509: certificate signed by unknown authority`) prevents rebuilding `Dockerfile.data-engineering` inside Docker Desktop's VM without developer trust configuration.
- `bandit`, `pip-audit`, `gitleaks`, `playwright` + `axe-core`, `locust`, mature PDF parsers (`pypdf`/`pdfplumber`), and OCR engines (`tesseract`/`paddleocr`) are not installed locally.
- Existing app DB `finmind` remains safely at `0002_bank_sync_rls` until the developer authorizes backup/restore rehearsal and upgrade.
- No qualified CA review of `FY 2026-27` tax rules has occurred.
