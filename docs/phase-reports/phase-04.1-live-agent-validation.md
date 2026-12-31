# Phase 4.1 Report — Real Agent Intelligence, Live Evaluation & Reliability

- **Date:** 2026-12-31
- **Status:** **`IMPLEMENTED BUT NOT LIVE-VERIFIED`** (`CONDITIONAL PASS` for hardening, holdout runner, verifier, adaptive routing, synthetic demo isolation, and full regression reconciliation; **live Groq LLM evaluation remains `BLOCKED` because `GROQ_API_KEY` is unset and outbound network is unavailable in this sandbox**).

## 1. Executive Summary

1. **Live-model evaluation harness (`benchmarks/agent_live/`):**
   - Created frozen **80-question independent holdout dataset** (`holdout_dataset_v1.json`, `agent-holdout-v1.0.0`) covering natural-language spending, typos/Hinglish, ambiguous FYs, multi-intent compound prompts, flexible SQL, documents, TDS reconciliation, supported/unsupported tax rules, multi-turn follow-ups, missing/conflicting facts, and direct/indirect prompt injections.
   - Created reproducible CLI runner (`run_live_eval.py`) supporting `--provider groq`, `--repeat N`, secret-free JSON reporting, p50/p95 latency, tokens, verification rate, and empty response rate. **Fails closed with exit code `2` when `GROQ_API_KEY` is absent** — never substitutes scripted results for live runs.
   - Honest no-LLM dry run (`--provider none`) scored **`40/80 (0.500)`** (`p50=0.22ms`, `p95=2.33ms`), confirming that half of the unseen holdout genuinely requires a live LLM provider.
2. **Adaptive routing hardened (`backend/agent/router.py`):** Expanded contextual/compound `FAST_PATH` guard (`it`, `that`, `previous result`, `other regime`, `instead`, `except`, `unless`, `also`, `because`, `why`, multiple `?`, compound `and` outside simple `between X and Y` / `income and expense`). Added optional `classify_intent_with_provider()` hook for structured model-assisted routing when uncertain.
3. **Deterministic verifier hardened (`backend/agent/verifier.py`):** Added structured claim-to-evidence bindings (`tool`, `field`, `currency`, `period`, `calculation_id`), **swapped income/expense detection**, **unsupported percentage detection**, and **overclaim/guarantee phrasing detection** (fixing a trailing `\b` regex bug caught by `test_phase4_1_hardening.py`).
4. **DB concurrency audit (`asyncio.gather`):** Verified every DB-backed tool handler in `backend/agent/tools/catalog.py` opens its own independent `AsyncSession` (`async with get_sessionmaker()() as session:` or `agent_readonly_session`). Zero shared mutable `AsyncSession` across parallel `COMPLEX_WORKFLOW` subtasks.
5. **Isolated public synthetic demo (`POST /api/agent/demo/run`):** Rate-limited (`8/min`), strictly synthetic fixtures, `private_data_gate_open=False`, `external_docs_allowed=False`, returns `demo_notice="SYNTHETIC DEMO DATA ONLY — NOT REAL FINANCIAL RECORDS."` and honest `live_llm_used=false` / `status="unavailable"` when no Groq key is set.
6. **Regression reconciliation (`189/190` explained & closed):**
   - Previous Phase 4 combined run (`190` items): `189 passed, 1 failed` (`test_phase4_eval_harness.py` before the 3 routing/adapter fixes).
   - Full re-run in Phase 4.1 (`tests/test_phase4_eval_harness.py` through `tests/test_sql_guard.py`): **`190 passed, 0 failed, 0 skipped, 0 deselected in 15.51s`** (plus `1` benign `AsyncMock` `RuntimeWarning` in `test_phase3_api.py`).
   - Separately tracked `BLOCKED`: `32` PostgreSQL-dependent tests in `test_agent.py` (`ConnectionRefusedError [WinError 1225]`).

## 2. Verification Commands & Results

- `.\venv\Scripts\python.exe -c "... get_settings() ..."` → `groq_key_set: False`, `env_groq_set: False`, `model: openai/gpt-oss-120b`, `private_gate: False`.
- `.\venv\Scripts\python.exe benchmarks\agent_live\run_live_eval.py --provider groq` → Exit `2` (`BLOCKED: GROQ_API_KEY is not set in environment. Refusing to fake live LLM evaluation.`).
- `.\venv\Scripts\python.exe benchmarks\agent_live\run_live_eval.py --provider none` → Exit `0` (`40/80 = 0.500`, `p50=0.22ms`, `p95=2.33ms`; report saved in `benchmarks/agent_live/reports/dry_run_no_llm_20261230_213908.json`).
- Full 190-test regression suite → Exit `0` (**`190 passed, 1 warning in 15.51s`**).
- `.\venv\Scripts\python.exe -m pytest tests/test_phase4_1_hardening.py tests/test_phase4_eval_harness.py tests/test_phase4_api.py -v -s --tb=short` → Exit `0` (**`7 passed in 3.80s`**; `[PHASE4_EVAL_SYNTHETIC] total=150 passed=150 (1.000) p50_ms=0.50 p95_ms=2.68`).

## 3. Exact Reproduction Command Outside Sandbox

```powershell
$env:GROQ_API_KEY = "your-groq-api-key"
.\venv\Scripts\python.exe benchmarks\agent_live\run_live_eval.py --provider groq --model openai/gpt-oss-120b --repeat 1
.\venv\Scripts\python.exe benchmarks\agent_live\run_live_eval.py --provider groq --model openai/gpt-oss-120b --limit 20 --repeat 3
```

## 4. Safety Gates Preserved

`AGENT_V2_PRIVATE_DATA_ENABLED=false`, `DOCS_REAL_UPLOADS_ENABLED=false`, `DOCUMENT_EXTERNAL_LLM_ENABLED=false`, `DE_EXECUTION_ENABLED=false`. Do not claim 100% real-world accuracy. Stopped before unrelated feature implementation.
