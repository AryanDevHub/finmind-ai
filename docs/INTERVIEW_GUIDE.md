# FinMind AI V2 — Technical Interview Defense Guide

> Every answer below maps directly to real source files and verified evidence. Never memorize fabricated claims — state verified scope and open gaps confidently.

1. **Why does FinMind exist?**
   - Most personal finance demos are either static dashboards or LLM wrappers that fabricate math and leak tenant data. FinMind separates deterministic `Decimal` finance, typed read-only tools, explainable ML, and verifiable evidence.
2. **Why a unified agent instead of separate chatbots?**
   - One backend orchestrator (`backend/agent/runtime.py`) enforces consistent authentication, pre-LLM policy gating (`policies.py`), tool budgets, SSE streaming, cancellation, and numeric verification across transactions, tax, documents, planning, and risk.
3. **Why a custom typed state machine instead of LangGraph?**
   - Fewer dependencies, zero framework lock-in, deterministic `fast_path` (zero-LLM calls for unambiguous lookups), explicit Pydantic tool validation (`registry.py`), and trivial offline unit testing (`tests/test_phase4_eval_harness.py`). See `docs/DECISIONS/0005-unified-agent-architecture.md`.
4. **Why must tax and planning math be deterministic?**
   - LLMs are probabilistic and cannot be trusted with statutory tax slabs, Sec `288A`/`288B` rounding, or amortization schedules. All math lives in `backend/financial/` using Python `Decimal` (`tests/test_phase3_tax_engine.py`, `tests/test_phase5_planning.py`).
5. **How is financial evidence verified?**
   - Facts retain document ID, page number, source quote, extraction method, normalized typed value, and confirmation status (`backend/documents/`). Agent replies pass `verify_agent_response()` (`backend/agent/verifier.py`) before marking `completed`.
6. **How is generated SQL restricted?**
   - Dual sandbox: (1) `sqlglot` AST allow-list (`backend/sql_guard.py`) permitting only a single `SELECT` over allow-listed views (`agent_transactions`, `agent_budgets`) with `LIMIT <= 100` and AST regeneration; (2) Postgres role `finmind_agent_ro` inside `READ ONLY` transactions with a `3,000 ms` statement timeout (`backend/database.py`).
7. **How does PostgreSQL tenant isolation work — and what is the honest gap?**
   - Primary control: authenticated app-layer `WHERE user_id = ...`. Defense-in-depth: `agent_readonly_session` switches to `finmind_agent_ro` (`0/33` public base tables, `rolsuper=f`, `rolbypassrls=f`) with `app.current_user_id` GUC. **Honest gap (`SEC-09`):** the FastAPI app DB role `finmind` is still the table owner (exempt from non-`FORCE` RLS).
8. **How are concurrent DB sessions & pool reuse kept safe?**
   - FastAPI uses async per-request `AsyncSession` via `get_session()`; Celery tasks use `create_task_engine()` (`NullPool`) so connections are never shared across event loops (`backend/database.py`). `agent_readonly_session` resets role/GUC on exit/rollback — verified live in `tests/test_phase1_1_integration.py` (`5/5`).
9. **How do agent streaming and cancellation work?**
   - `run_unified_agent()` accepts an async `on_event` callback emitting typed events (`run_started`, `tool_started`, `tool_completed`, `evidence_available`, `response_completed`, `run_cancelled`) and checks `ctx.cancel_event.is_set()` before every step and tool execution (`backend/agent/runtime.py`).
10. **How is document extraction evaluated?**
    - Separately on a 57-fixture synthetic dev corpus (`F1=1.000`) and a **frozen 32-fixture unseen holdout** (`cls=27/28`, `fy=21/23`, `P=1.000`, `R=0.954`, `F1=0.976`), never editing expected labels to pass. Real OCR/mature PDF wheels remain `BLOCKED` offline.
11. **How was the LightGBM `best_iteration=1` bug diagnosed?**
    - `first_metric_only=False` + `scale_pos_weight=28.58` caused unweighted validation `binary_logloss` to rise (`0.15116→0.17173`) immediately after round 1 even as AP climbed (`0.335→0.414`). Switching to `first_metric_only=True` in `ml_models/train_ieee.py` raised real-data IEEE-CIS `PR-AUC` from `0.2067` to `0.4732` (`2.29x`, `best_iter=305`).
12. **Why wasn't the V2 29-feature fraud model auto-promoted?**
    - Although V2 scored `PR-AUC 0.6824` vs V1 `0.6232` on the unseen synthetic holdout, online Redis Lua parity for the 29-feature contract is not yet implemented, and FinMind enforces strict human-approved promotion (`ml_models/registry.py`, active V1 `a5c138cbc1af` SHA-256 verified).
13. **How are ONNX and TreeSHAP used?**
    - Trained LightGBM exports to ONNX Runtime for fast deterministic scoring (`0.009ms` raw model p50, `36.46ms` full API `/transaction/add` p50), isotonic regression calibrates scores into probabilities, and native TreeSHAP produces per-feature attributions rendered as 2-row bars (`web/src/components/ShapBars.tsx`).
14. **How do Data Engineering watermarks, duplicates, and exact-paise reconciliation work?**
    - `watermark.py` uses monotonic compound comparators to prevent skipping late-arriving ties; `loaders.py` stores `amount_paise INTEGER` (never floating-point INR); `quality/reconciliation.py` enforces `0 paise diff` between source and warehouse (`docs/DATA_ENGINEERING_BENCHMARKS.md`).
15. **How did code splitting change the frontend bundle — carefully phrased?**
    - Route-level `React.lazy` + vendor `manualChunks` (`web/vite.config.ts`) cut the *entry script* from `1,064.35 kB` to `156.24 kB` (`46.10 kB` gzip) with `0` warnings. We explicitly note `vendor-charts` (`434.46 kB` / `115.18 kB` gzip) loads with Overview — so it is **not** an 85.3% full page-load reduction.
16. **Why separate Public Demo (Profile A) from Private-Data App (Profile C)?**
    - Profile A uses strictly synthetic data with `8/min` rate limiting and all 4 sensitive gates `false`, making it safe to showcase immediately (`CONDITIONAL GO`). Profile C requires closing `SEC-09`, OCR/PDF wheels, CA tax sign-off, and full `120b` agent eval (`NO-GO`).
17. **What remains unverified?**
    - Container build behind host-proxy TLS (`x509`), full `120b` 80-prompt run, `bandit`/`pip-audit`/`gitleaks`, automated `axe-core`/Lighthouse, real OCR wheels, non-owner app RLS role, and qualified CA review of `FY 2026-27`.
