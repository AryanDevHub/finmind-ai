# FinMind AI — Performance & Latency Report (Phase 9)

> Last updated: **2026-12-31**
> Hardware/runtime: Windows local dev host, Python `3.13.2`, Node `v22.14.0`, Docker Desktop PostgreSQL `16.15` (`127.0.0.1:5432`, isolated `finmind_test`), Redis `7-alpine` (`127.0.0.1:6379`, isolated `db15`).
> **Honesty notice:** These are single-client in-process `TestClient` latency probes (NOT distributed Locust load tests). `locust` is not installed locally. No concurrent throughput/RPS SLA is claimed.

## 1. Live Backend API Latencies (`finmind_test` + Redis `db15`)

| Endpoint | `n` | Status | `p50` (ms) | `p95` (ms) | Min–Max (ms) | Notes |
|---|---:|---:|---:|---:|---:|---|
| `GET /health` | 20 | `200` | `1.82` | `2.11` | `1.60–2.11` | Liveness + security headers |
| `GET /ready` | 20 | `200` | `17.82` | `24.01` | `16.42–24.01` | Live PG 16 + Redis 7 check |
| `GET /api/agent/config` | 15 | `200` | `5.71` | `10.90` | `4.89–10.90` | Auth + safe gate flags |
| `GET /api/risk/policy` | 20 | `200` | `7.40` | `10.64` | `6.47–10.64` | Active model `a5c138cbc1af` |
| `GET /transactions/me` | 20 | `200` | `21.00` | `107.77` | `18.77–107.77` | Authenticated PG query |
| `GET /budgets/me` | 20 | `200` | `21.19` | `33.52` | `17.68–33.52` | Authenticated PG query |
| `POST /budget/set` | 10 | `200` | `31.73` | `233.44` | `29.32–233.44` | PG upsert + commit |
| `POST /transaction/add` | 10 | `200` | `36.46` | `229.51` | `32.69–229.51` | Redis velocity + ONNX LightGBM + TreeSHAP + PG write |
| `POST /api/financial/tax/calculate` (`FY 2025-26`) | 15 | `200` | `5.84` | `8.87` | `5.20–8.87` | Deterministic `Decimal` tax engine |
| `POST /api/planning/loans/schedule` | 15 | `200` | `9.93` | `13.98` | `8.68–13.98` | 120-month pure-`Decimal` amortization |
| `POST /api/agent/demo/run` (`fast_path`) | 12 | `200` / `429` | `14.10` | `16.40` | `2.90–16.40` | Zero-LLM deterministic; `429` after 8/min verified! |
| `POST /auth/login` (bcrypt cost 12) | 1 | `200` | `509.03` | — | — | Intentionally slow password KDF |

*Cleanup verified:* all 7 temporary `phase9_perf_*@example.com` users were deleted from `finmind_test` after measurement.

## 2. Phase 9 Optimization: Domain-Scoped Agent Tool-Schema Filtering

Before Phase 9, `backend/agent/runtime.py` exported all 44 tool JSON schemas (`60,483` chars, ~`6,700` Groq prompt tokens) on every LLM turn. Profiling revealed that **6 tax-calculation schemas alone accounted for `35,666` chars (`59%`)** of the entire registry payload. **Phase 9.1 flattened those 6 schemas (`tax`: `37,063 → 18,032` chars, `-51.3%`; total 44-tool registry: `60,483 → 41,755` chars, `-31.0%`, incl. `+303`-char `run_sql_query` view schema contract).**

Tail-latency analysis of `live_groq_20261231_100617.json` (`p95 = 41,469.55ms`) confirmed the main driver was multi-turn LLM calls (`48/80` had `mc > 1`, `total_mc = 133`) hitting Groq free-tier TPM limits, while deterministic `fast_path`/`complex_workflow`/policy refusals completed in **`0.13–40.22ms` (`0` tokens)**. See [phase-09.1-final-agent-optimization.md](phase-reports/phase-09.1-final-agent-optimization.md).

Adding `_select_tool_names_for_decision()` in [backend/agent/runtime.py](../backend/agent/runtime.py) achieved:

| Sample Query | Tools Exported | Schema Chars | Share of Full `60,483` |
|---|---:|---:|---:|
| `"what was my biggest expense category in 2026-12"` | `24 / 44` | **`9,476`** | **`15.7%` (`-84.3%`)** |
| `"show flagged transactions"` | `20 / 44` | **`8,267`** | **`13.7%` (`-86.3%`)** |
| `"why was health budget crossed"` | `32 / 44` | **`16,872`** | **`27.9%` (`-72.1%`)** |
| `"am i doing okay financially"` | `32 / 44` | **`16,872`** | **`27.9%` (`-72.1%`)** |
| `"compare my Form 16 TDS with 26AS FY 2025-26"` | `25 / 44` | `44,233` | `73.1%` |
| `"tax on 12.75L salary under new regime FY 2025-26"` | `31 / 44` | `45,483` | `75.2%` |

Verified by `pytest tests/test_phase4_eval_harness.py tests/test_phase9_release_checks.py tests/test_phase5_planning.py tests/test_phase6_ml_lifecycle.py -q` (**`78 passed in 6.68s`**) and live Groq `ho-01` latency drop (`3.5s` → **`1.42s`**!).

## 3. Data Engineering & Frontend Performance References

- **DE Scale Benchmarks:** see [DATA_ENGINEERING_BENCHMARKS.md](DATA_ENGINEERING_BENCHMARKS.md) (`100k`: `0.166s` Pandas + `6.208s` SQLite; `1M`: `1.797s` Pandas, both `0 paise diff`; `10M` not executed).
- **Frontend Build Chunks:** see [FRONTEND_PERFORMANCE.md](FRONTEND_PERFORMANCE.md) (`index-C96yzWI1.js` = `156.24 kB / 46.10 kB gzip`, `vendor-charts` = `434.46 kB / 115.18 kB gzip`, 0 warnings; LCP/CLS/INP/Lighthouse not measured locally).
