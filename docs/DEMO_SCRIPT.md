# FinMind AI V2 — 3–5 Minute Technical Demonstration Script

> **Honesty rule:** Never present synthetic Guest Demo data as real bank records, never claim an unrecorded video exists, and label deterministic/fast-path outputs honestly vs live Groq calls.

## Setup Before Recording (~60s)
```powershell
# Terminal 1: Start healthy DB & Redis (already verified locally)
docker compose up -d postgres redis

# Terminal 2: Preview built frontend (Guest Demo Mode — zero account needed)
Set-Location web
npx vite preview --host 127.0.0.1 --port 4173 --strictPort
```
*(Optional for live Groq `/api/agent/demo/run`: run backend with `ENVIRONMENT=dev` and `.env` containing `GROQ_API_KEY`; note default `AGENT_V2_PRIVATE_DATA_ENABLED=false` stays off.)*

## Minute-by-Minute Walkthrough (Target: 4 Minutes)

1. **0:00–0:35 — Problem & Safe Recruiter Entry (`#/`, Overview)**
   - Open `http://127.0.0.1:4173` → click **Guest Demo Mode** (`"Hi, Rohan"`, clearly labelled synthetic telemetry).
   - Point out: zero account signup, zero real bank data, dual-theme light/dark toggle, RBAC-hidden `Data Ops` tab for non-admins.
2. **0:35–1:25 — Explainable Transaction Risk (`#/activity` + Inspection Drawer)**
   - Click a flagged synthetic transaction (e.g., high-risk card/crypto pattern).
   - Show the **FraudGauge** (`LOW` / `MEDIUM` / `HIGH` / `CRITICAL`, icon + text, never color alone) and the 2-row **TreeSHAP** contribution bars explaining *why* it scored high.
   - Mention: active serving model is ONNX LightGBM `a5c138cbc1af` (simulated data, `auto_block_enabled=False`); separate IEEE-CIS real-data benchmark fixed `best_iteration=1` (`PR-AUC 0.2067 → 0.4732`).
3. **1:25–2:20 — Unified AI Intelligence Workspace (`#/intelligence`)**
   - Open the dedicated **AI Intelligence** workspace (lazy-loaded `10.72 kB` chunk).
   - Explain the 3 adaptive modes: `fast_path` (zero-LLM deterministic), `standard` (bounded tool loop), `complex_workflow` (parallel read subtasks).
   - Show live Groq evidence from `benchmarks/agent_live/reports/live_groq_20261231_100617.json` (`51/80` on `openai/gpt-oss-20b`, `12/14` slice on `120b`), domain-scoped schema filtering (`-72%` to `-86%` non-tax chars), and how the 6 pre-LLM policy regex fixes block prompt injection/prohibited actions before the LLM sees them.
4. **2:20–3:10 — Deterministic Tax & Financial Planning (`#/tax`, `#/planning`)**
   - Run an `FY 2025-26` Old vs New regime check (`Decimal`-exact, Sec `288A`/`288B` rounding) and point out the `FY 2026-27` `requires_review` (`409 Conflict`) safety gate.
   - Show Form 16 vs Form 26AS synthetic evidence & reconciliation findings (`<untrusted_data>` framing).
   - Show a pure-`Decimal` loan EMI / amortization schedule (`₹15,00,000 @ 9.5% / 120 mo = ₹19,409.63`).
5. **3:10–4:00 — Data Engineering & Engineering Rigor (Terminal / Docs)**
   - Briefly show `data_engineering/worker.py` (isolated from `backend/tasks.py` FastAPI/ML/torch imports), `DATA_ENGINEERING_BENCHMARKS.md` (`1M` Pandas `1.797s`, `0 paise diff`), and `INTEGRATION_TESTING.md` (`105/105` live PG 16 + `pgvector 0.8.7` + Redis 7 tests, `0/33` base tables to `finmind_agent_ro`).
   - Close on honesty: explain the 3 separate release profiles (Profile A `CONDITIONAL GO`, Profile B `PARTIALLY VERIFIED`, Profile C `NO-GO`).
