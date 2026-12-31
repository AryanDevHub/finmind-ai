# FinMind AI V2 — Final Release Evidence Index (Phase 10)

> Every quantitative claim in `README.md`, `RESUME_PROJECT_BULLETS.md`, `TECHNICAL_CASE_STUDY.md`, and `phase-10-final-release.md` traces directly to an artifact below.
> **Base Git commit:** `ef65dff` (`109+` working-tree files across Phases 0–10; uncommitted pending developer review).

| Claim / Metric | Evidence File / Command | Tier |
|---|---|---|
| Live PG 16.15 (`pgvector 0.8.7`) + Redis 7 (`db15`) integration (`105/105`) | [INTEGRATION_TESTING.md](INTEGRATION_TESTING.md) · `tests/test_phase1_1_integration.py`, `test_security.py`, `test_api.py`, `test_agent.py`, `test_bank_sync.py`, `test_alerts.py` | `INTEGRATION_VERIFIED` |
| `0001→0009→0003→0009` migrations & `0002` downgrade fix | [INTEGRATION_TESTING.md](INTEGRATION_TESTING.md) · [20261011_0900_0002_bank_sync_and_rls.py](../alembic/versions/20261011_0900_0002_bank_sync_and_rls.py) | `INTEGRATION_VERIFIED` |
| `finmind_agent_ro` = `0/33` public base tables | [INTEGRATION_TESTING.md](INTEGRATION_TESTING.md) · PostgreSQL catalog audit on `finmind_test` | `INTEGRATION_VERIFIED` |
| Live Groq 80-prompt holdout (`51/80` `gpt-oss-20b`, `12/14` `120b` slice) | [live_groq_20261231_100617.json](../benchmarks/agent_live/reports/live_groq_20261231_100617.json) · [AGENT_EVALUATION.md](AGENT_EVALUATION.md) | `RUNTIME_VERIFIED` |
| Scripted 150-task agent orchestration (`150/150`) | `tests/test_phase4_eval_harness.py` · [AGENT_EVALUATION.md](AGENT_EVALUATION.md) | `UNIT_TESTED` |
| Agent tool-schema optimization (`tax`: `37,063 → 18,032`, `-51.3%`; total `60,483 → 41,755`, `-31.0%`) | [PERFORMANCE.md](PERFORMANCE.md) · [backend/agent/tools/catalog.py](../backend/agent/tools/catalog.py) · [backend/agent/runtime.py](../backend/agent/runtime.py) | `RUNTIME_VERIFIED` |
| Live Groq `120b` unseen paraphrase set (`13/16` raw, `14/16` semantic, `6/6` security `<1ms`) | [live_groq_p91_120b_paraphrase_20261231_103335.json](../benchmarks/agent_live/reports/live_groq_p91_120b_paraphrase_20261231_103335.json) · [phase-09.1-final-agent-optimization.md](phase-reports/phase-09.1-final-agent-optimization.md) | `RUNTIME_VERIFIED` |
| 6 pre-LLM policy regex fixes | [backend/agent/policies.py](../backend/agent/policies.py) · [phase-09-integration-reliability.md](phase-reports/phase-09-integration-reliability.md) | `UNIT_TESTED` |
| Live API latencies + `403`/`409`/`429` + headers + AES-256-GCM `v2:` | [PERFORMANCE.md](PERFORMANCE.md) · [SECURITY_VALIDATION.md](SECURITY_VALIDATION.md) | `INTEGRATION_VERIFIED` |
| `npm audit --omit=dev` (`0` vulns) & secret scan (`0` hits) | [SECURITY_VALIDATION.md](SECURITY_VALIDATION.md) | `RUNTIME_VERIFIED` |
| IEEE-CIS `590,540` rows (`PR-AUC 0.2067 → 0.4732`, `2.29x`) | [ML_EXPERIMENTS.md](ML_EXPERIMENTS.md) · [MODEL_CARD.md](MODEL_CARD.md) · `ml_models/benchmarks/` | `RUNTIME_VERIFIED` |
| Active V1 model `a5c138cbc1af` (`5/5` SHA-256) | `ml_models/registry/manifest.json` · [MODEL_CARD.md](MODEL_CARD.md) | `UNIT_TESTED` |
| V2 synthetic candidate (`PR-AUC 0.6824`, `NOT PROMOTED`) | [ML_EXPERIMENTS.md](ML_EXPERIMENTS.md) · [MODEL_CARD.md](MODEL_CARD.md) | `RUNTIME_VERIFIED` (Synthetic) |
| Document extraction dev (`57` docs) & frozen holdout (`32` docs, `F1=0.976`) | [DOCUMENT_INTELLIGENCE.md](DOCUMENT_INTELLIGENCE.md) · [phase-02.1-document-hardening.md](phase-reports/phase-02.1-document-hardening.md) | `UNIT_TESTED` |
| Deterministic tax engine (`106` tests) & planning (`63` tests) | [TAX_ENGINE.md](TAX_ENGINE.md) · [FINANCIAL_PLANNING.md](FINANCIAL_PLANNING.md) | `UNIT_TESTED` |
| DE benchmarks (`1M` Pandas `1.797s`, `0 paise diff`; `3/3` PySpark) | [DATA_ENGINEERING_BENCHMARKS.md](DATA_ENGINEERING_BENCHMARKS.md) · [phase-07-data-engineering.md](phase-reports/phase-07-data-engineering.md) | `RUNTIME_VERIFIED` |
| Isolated `de_worker` (`0` forbidden imports) | [data_engineering/worker.py](../data_engineering/worker.py) · `tests/test_phase9_release_checks.py` | `UNIT_TESTED` |
| Frontend Vitest (`66/66`), Vite build (`156.24 kB` entry, `0` warnings) | [FRONTEND_PERFORMANCE.md](FRONTEND_PERFORMANCE.md) · [ACCESSIBILITY.md](ACCESSIBILITY.md) | `UNIT_TESTED` |
| Verified Guest Demo screenshot (mobile dark mode) | [docs/assets/finmind-mobile-overview.png](assets/finmind-mobile-overview.png) | `RUNTIME_VERIFIED` |
| Docker Hub TLS blocker diagnosis (`proxy_cert_*.pem` vs Docker VM) | [DEPLOYMENT.md](DEPLOYMENT.md) · [phase-10-final-release.md](phase-reports/phase-10-final-release.md) | `BLOCKED` |
