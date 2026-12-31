# Changelog

All notable changes in the **FinMind AI V2 Evolutionary Engineering Program** (Phases 0–10 + Phase 9.1, 2026-12-31).

## [2.0.0-rc1] — V2 GitHub Release (2026-12-31)

### Summary
- **Security Architecture:** JWT + rotating HttpOnly refresh cookies (reuse-family revocation), DB-backed RBAC (`require_admin`), CSRF origin checks, decoupled AES-256-GCM envelope encryption (`v2:<kid>:`), `audit_logs`, `X-Request-ID`, redacting JSON logs, `8/min` demo rate limiting (`429`), and hardened `.gitignore`/`.env.example`.
- **Document Intelligence (`backend/documents/`):** Encrypted backend vault outside web root, OWASP upload boundaries, SHA-256 tenant deduplication, structured evidence & Form 16/26AS reconciliation, 57 synthetic dev fixtures + 32 frozen holdout fixtures (`F1=0.976`).
- **Deterministic Tax & Planning (`backend/financial/`):** Versioned pure-`Decimal` Indian tax engine (`FY 2024-25` historical, `FY 2025-26` active, `FY 2026-27` gated `409 / requires_review`), Sec `288A`/`288B` rounding, OWASP CSV formula protection, EMI/amortization, goals, emergency reserves, recurring detection, non-mutating scenarios, and proactive insights.
- **Unified AI Agent (`backend/agent/`):** 44 typed Pydantic tools, custom Python orchestration (`fast_path` / `standard` / `complex_workflow`), SSE streaming, memory, deterministic verifier, `sqlglot` AST guard, domain-scoped tool filtering (`-72%` to `-86%` non-tax chars), compact flat tax schemas (`37,063 → 18,032` chars, `-51.3%`; full registry `60,483 → 41,755` chars, `-31.0%`), and exact `run_sql_query` view schema contract.
- **Live Integration & Agent Optimization (Phases 9 & 9.1):** Single clean `105/105` live PostgreSQL 16.15 (`pgvector 0.8.7`) + Redis 7 (`db15`) pass, `0/33` base tables to `finmind_agent_ro`, fixed `0002` `DROP VIEW` downgrade bug, isolated `--with-pg-sql` synthetic eval mode, live `gpt-oss-20b` (`51/80 = 63.75%`), live `gpt-oss-120b` unseen paraphrase set (`13/16` raw / `14/16` semantic, `6/6` security blocked pre-LLM `<1ms`), and hardened secret-exfiltration/policy regexes.
- **Fraud ML Lifecycle (`ml_models/`):** Diagnosed & fixed LightGBM `best_iteration=1` on `590,540`-row IEEE-CIS (`PR-AUC 0.2067 → 0.4732`, `2.29x`, `ROC-AUC ~0.826 → 0.8754`); added SHA-256 registry, PSI/KS drift monitor, risk policy (`auto_block_enabled=False`), and feedback API. Retained active V1 `a5c138cbc1af` (V2 29-feature synthetic candidate `PR-AUC 0.6824` remains experimental).
- **Data Engineering (`data_engineering/`):** Dedicated `data_engineering/worker.py` (`de_celery_app` on queue `data_engineering`), compound watermarks, data contracts, quarantine, exact-paise reconciliation, OpenLineage-compatible JSONL, Windows SQLite handle fix, `100k` (`0.166s`) / `1M` (`1.797s`) Pandas benchmarks (`0 paise diff`), `100k` SQLite load (`6.208s`), and historical local PySpark (`~100.5k` rows in `128.45s`).
- **Frontend Performance & UX (`web/`):** Route-level `React.lazy` + vendor `manualChunks` (`index-C96yzWI1.js` `1,064.35 → 156.24 kB`, `-85.3%` entry chunk; `vendor-charts = 434.46 kB` separate, `0` warnings), lazy `AIIntelligenceView` (`#/intelligence`), RBAC-hidden `Data Ops`, skip link, live webview QA fixes (`InspectionDrawer`, `ShapBars`), and `66/66` Vitest.
- **Documentation & Repository Release:** Rewrote `README.md` with verified screenshot (`docs/assets/finmind-mobile-overview.png`), converted `110` Windows `file:///` links to repo-relative links (`0` broken links), added `ARCHITECTURE.md` (Mermaid diagrams), `DEPLOYMENT.md`, `TECHNICAL_CASE_STUDY.md`, `DEMO_SCRIPT.md`, `RESUME_PROJECT_BULLETS.md`, `INTERVIEW_GUIDE.md`, and `RELEASE_EVIDENCE.md`.

### Known Limitations
- Public hosted deployment: **not deployed** (local Guest Demo Mode only: `http://127.0.0.1:4173`).
- Authenticated private-data app (Profile C): **`NO-GO`** (all 4 default safety gates remain `false`).
- Full optimized 80-prompt `gpt-oss-120b` evaluation: **pending** (free-tier TPM/TPD limits).
- Mature PDF parsing (`pypdf`/`pdfplumber`) and scanned OCR (`tesseract`/`paddleocr`): **blocked** offline.
- Experimental V2 fraud model: **not promoted** pending Redis Lua 29-feature parity.
- Containerized `de_worker` build: **blocked** locally behind host-proxy TLS CA (`x509`).
- `SEC-09`: FastAPI owner DB role exempt from non-`FORCE` RLS (`finmind_agent_ro` itself is isolated to `0/33` base tables).
- `FY 2026-27` tax rules: **`requires_review`** (`409 Conflict`, no qualified CA review).
- Automated `axe-core`/Lighthouse and Python scanners (`bandit`, `pip-audit`, `gitleaks`): **not installed** locally.

*(No fabricated prior versions; previous repo state was base commit `ef65dff`.)*
