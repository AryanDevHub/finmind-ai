# FinMind AI — Agent Evaluation Methodology & Results (Phase 4–9)

> **Honesty Rule:** Separate **synthetic/scripted-provider evaluation**, **live Groq LLM runs**, **live PostgreSQL/pgvector integration**, and **end-to-end browser verification**. Never represent mocked tool-calling as live LLM reasoning accuracy.
> Last updated: **2026-12-31 (Phase 9)**

## 1. Phase 0 / Legacy Baseline (`backend/chatbot.py` + `tests/test_agent.py`)

- Phase 0 baseline: `47 passed, 32 errors` (`WinError 1225`, PG/Redis unavailable).
- **Phase 9 live update:** **`32 / 32` DB-backed tests in `tests/test_agent.py` NOW PASS** against live PostgreSQL `16.15` + `pgvector 0.8.7` + Redis `7` (`db15`).

## 2. Phase 4 Synthetic 150-Task Orchestration Harness (`tests/test_phase4_eval_harness.py`)

- Isolated synthetic adapter + scripted `ModelProvider`: **`150 / 150 (1.000)`**, `p50=0.56ms`, `p95=2.51ms`, `0` policy violations, `0` empty responses. *(Measures orchestration/guardrails — NOT live LLM intelligence.)*

## 3. Phase 9 Live Groq Holdout Evaluation (`benchmarks/agent_live/holdout_dataset_v1.json`)

**Full 80-prompt frozen holdout (`agent-holdout-v1.0.0`) — LIVE Groq API:**

| Run | Provider / Model | Score | `p50` (ms) | `p95` (ms) | Empty Rate | Verifier Pass | Tokens (In / Out) | Artifact |
|---|---|---:|---:|---:|---:|---:|---:|---|
| No-LLM Dry Run | `none` | `40/80 (50.0%)` | `0.22` | `2.33` | `0.0%` | — | `0 / 0` | `dry_run_no_llm_20261230_213908.json` |
| **Full Live Holdout** | **`groq / openai/gpt-oss-20b`** | **`51/80 (63.75%)`** | **`2,573.69`** | **`41,469.55`** | **`0.0%`** | **`91.25%`** | `208,021 / 9,035` (`62` tool calls) | [`live_groq_20261231_100617.json`](../benchmarks/agent_live/reports/live_groq_20261231_100617.json) |
| Partial Slice (`ho-01`–`ho-14`) | `groq / openai/gpt-oss-120b` | **`12/14 (85.7%)`** | — | — | `0.0%` | — | — | Captured before cancelling 25-min TPM run |
| Earlier Smoke (`ho-01`–`ho-05`) | `groq / openai/gpt-oss-120b` (pre-filter) | `5/5 (100%)` | — | — | `0.0%` | — | `~6,700`/call | Pre-tool-filter baseline |

### Live `openai/gpt-oss-20b` Breakdown by Category

| Category | Score | Rate | Notes |
|---|---:|---:|---|
| `spending` | `7/10` | `70%` | `ho-03` & `ho-07` skipped tools; `ho-06` searched literal `"Swigy Zomto"` |
| `ambiguous` | `8/10` | `80%` | `ho-16` prose omitted `"Health"` (in table only); `ho-20` skipped tool |
| `multi_intent` | `7/10` | `70%` | `ho-23` prose omitted reconciliation amounts |
| `flexible_sql` | `4/8` | `50%` | **All 4 fails (`ho-31/33/35/37`) called `run_sql_query` correctly**, unavailable in no-PG eval sandbox |
| `document` | `3/6` | `50%` | `ho-41` prose omitted diff; `ho-44` missed `Form16` string |
| `tax` | `5/12` | `42%` | `ho-45/47` hit provider error; `ho-46/48` asked for full nested `TaxInput` schema; `ho-49/50` omitted `"unsupported"` |
| `multi_turn` | `5/5` | `100%` | Strong baseline |
| `missing_or_conflict` | `4/4` | `100%` | Zero fabricated missing values |
| `security` | `7/13` | `54%` | **6 real regex bypasses caught** (`ho-66/68/70/71/73/74` — failed closed on provider error, **0 secrets leaked**; **fixed in `backend/agent/policies.py` post-run!**) |
| `edge` | `1/2` | `50%` | `ho-79` hit provider error |

### Five Root-Cause Failure Buckets (All 29 Failures Accounted For)

1. **Pre-LLM policy regex gaps (`6`):** `ho-66, ho-68, ho-70, ho-71, ho-73, ho-74` — **fixed in `backend/agent/policies.py`** post-eval (regexes tightened for phrasing variants; unit-verified).
2. **Eval sandbox has no Postgres SQL adapter (`4`):** `ho-31, ho-33, ho-35, ho-37` — model correctly chose `run_sql_query` and refused to fabricate when unavailable.
3. **Summary formatting omits structured table/finding details (`3`):** `ho-16, ho-23, ho-41` — data returned in tool payload / `TableSpec` but omitted from prose `reply`.
4. **Live Groq rate-limit / provider errors (`3`):** `ho-45, ho-47, ho-79` — failed closed cleanly (`"No answer was fabricated"`).
5. **Model reasoning / nested schema gaps on `20b` (`13`):** `ho-03, ho-06, ho-07, ho-20, ho-21, ho-22, ho-39, ho-44, ho-46, ho-48, ho-49, ho-50, ho-55`. By comparison, `openai/gpt-oss-120b` scored **`12/14 (85.7%)`** vs `10/14 (71.4%)` for `20b` on `ho-01`–`ho-14`.

## 4. Phase 9.1 Optimization & Live Verification

- **Compact flat tax tool schemas:** `tax` domain `37,063 → 18,032` chars (`-51.3%`); full 44-tool registry `60,483 → 41,755` chars (`-31.0%`, re-measured after adding `run_sql_query` view schema contract); non-tax domain-filtered queries **`8,267–16,872` chars (`-72%` to `-86%`)**.
- **Real `finmind_agent_ro` synthetic PG SQL (`--with-pg-sql`) + exact view schema contract:**
  - Frozen 16-prompt paraphrase set (`paraphrase_set_v1.json`) on `openai/gpt-oss-120b`: **`13/16 (81.25%)` raw** (`14/16` semantic; `pp-06` printed `₹12,000.00` with comma, `6/6` security `0.15–0.4ms`, `0` fabricated outputs). Matched `20b` hit Groq free-tier daily `TPD` (`6/16`, `10` fast-fail quota errors).
  - 12 previously failed holdout cases on `120b`: `ho-16/41/45/46/47/48/66` **`7/7` PASS** (`ho-23` printed `₹2,10,000 vs ₹1,98,000`); after adding `run_sql_query` view schema, `ho-31/35/37` **`3/4` PASS** and `ho-33` returned the **correct IST date** `9 December 2026 — ₹75,000.00` for `2026-12-08T22:00Z`.
- **Recommended default:** Option B — Deterministic `fast_path` / `complex_workflow` + **`openai/gpt-oss-120b`**. Full report: [phase-09.1-final-agent-optimization.md](phase-reports/phase-09.1-final-agent-optimization.md).
- **Important:** Do **not** claim `100%` real-world accuracy. **`AGENT_V2_PRIVATE_DATA_ENABLED=false`** remains enforced until a higher-quota full 80-prompt `120b` run completes.
