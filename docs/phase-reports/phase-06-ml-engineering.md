# Phase 6 Report — Advanced Fraud Detection, Explainable ML & Model Lifecycle

- **Date:** 2026-12-31
- **Status:** **`CONDITIONAL PASS`** (`best_iteration=1` root cause proven and fixed on real 590,540-row IEEE-CIS data; Track B unseen holdout verified; shared point-in-time feature contract, parity tests, SHA-256 registry, drift monitor, risk policy, `/api/risk/*`, 44-tool agent integration, `RiskFeedbackPanel.tsx`, Alembic `0009` offline DDL, `267/267` backend unit tests, `60/60` Vitest tests, and `tsc --noEmit && vite build` all passed; live PostgreSQL/Redis persistence and V2 online Redis parity remain `BLOCKED` locally)
- **Next Phase:** Phase 7 — Data Engineering and Warehouse Reliability (NOT started; stop here)

---

## 1. Executive Summary

Phase 6 transformed FinMind AI's fraud subsystem into a reproducible, auditable ML lifecycle while keeping `a5c138cbc1af` active in production serving (pending live Redis V2 feature parity) and keeping all safety gates `false`:

1. **Solved the IEEE-CIS `best_iteration=1` anomaly on real data (`590,540` rows):** `train_ieee.py` left `first_metric_only=False` in `lgb.early_stopping(100)`. Because LightGBM automatically evaluates unweighted `binary_logloss` alongside `average_precision`, and `scale_pos_weight=28.58` caused unweighted `binary_logloss` to rise monotonically from tree #1 (`0.15116 → 0.15172 → 0.17173`) while `average_precision` climbed (`0.33505 → 0.38572 → 0.41446`), training literally halted at iteration 1. Fixing `first_metric_only=True` raised PR-AUC from **`0.2067` → `0.4618`** (`2.23x`, `+123.4%` relative), and switching to unweighted `binary_logloss` reached **`ROC-AUC=0.8754`**, **`PR-AUC=0.4732`** (**`2.29x` / `+128.9%` relative** vs `0.2067`; **`13.6x prev`** = `PR-AUC ÷ test class prevalence` `0.4732 / 0.0348`), **`R@1%FPR=0.403`**, **`ECE=0.005 → 0.0045`** (`best_iteration=305`).
2. **Eliminated training-serving skew:** Built [features.py](../../ml_models/features.py) with canonical 9 expense categories (removing the `cat_Salary` fallback mismatch in `scorer.py`) and strictly causal `t_prev < t_curr` windows verified by automated batch-vs-online parity tests.
3. **Evaluated Track B unseen synthetic holdout (`seed=1042`):** 29-feature unweighted LightGBM V2 beat V1 (`ROC-AUC 0.9303 vs 0.9132`, `PR-AUC 0.6824 vs 0.6232`, `R@1%FPR 0.7511 vs 0.6718`, `account_takeover 0.868 vs 0.632`, `spree 0.636 vs 0.295`, `slow_drip 0.195 vs 0.104`). Deployed artifact `a5c138cbc1af` is intentionally retained until `backend/velocity.py` Lua scripts serve V2 features online.
4. **Hardened serving, policy, registry, monitoring & feedback:** Added `policy.py`, `registry.py` (initialized with active SHA-256-verified `a5c138cbc1af`), `monitoring.py` (PSI/KS separating data drift from performance degradation), hardened `scorer.py` (`explain_structured()` with TreeSHAP additivity check + `score_unavailable()` returning `UNSCORED`), Alembic `0009_phase6_ml_lifecycle`, `/api/risk/*`, 2 read-only agent tools (**44 total**), and `RiskFeedbackPanel.tsx` inside `InspectionDrawer.tsx`.

---

## 2. Files Created & Modified

### Created
- [ml_models/features.py](../../ml_models/features.py)
- [ml_models/policy.py](../../ml_models/policy.py)
- [ml_models/registry.py](../../ml_models/registry.py) & `ml_models/registry/manifest.json`
- [ml_models/monitoring.py](../../ml_models/monitoring.py)
- [ml_models/experiments.py](../../ml_models/experiments.py)
- `ml_models/benchmarks/ieee_cis_baseline_v1_best_iter_1.{json,md}` (archived original broken run)
- `ml_models/experiments/phase6_track_b_results.json` & `phase6_track_b_comparison.csv`
- [backend/risk_router.py](../../backend/risk_router.py)
- [alembic/versions/20261231_2100_0009_phase6_ml_lifecycle.py](../../alembic/versions/20261231_2100_0009_phase6_ml_lifecycle.py)
- [web/src/lib/riskApi.ts](../../web/src/lib/riskApi.ts)
- [web/src/components/RiskFeedbackPanel.tsx](../../web/src/components/RiskFeedbackPanel.tsx)
- [tests/test_phase6_ml_lifecycle.py](../../tests/test_phase6_ml_lifecycle.py)
- [docs/DECISIONS/0007-fraud-ml-lifecycle-architecture.md](../DECISIONS/0007-fraud-ml-lifecycle-architecture.md), [docs/FRAUD_DETECTION.md](../FRAUD_DETECTION.md), [docs/ML_EXPERIMENTS.md](../ML_EXPERIMENTS.md), [docs/ML_MONITORING.md](../ML_MONITORING.md)

### Modified
- [ml_models/train_ieee.py](../../ml_models/train_ieee.py) (fixed `first_metric_only=True`, added unweighted `logloss`, dataset SHA-256, `R@1%/5%FPR`, `alerts/1k`, `log_loss`, dependency versions)
- [ml_models/scorer.py](../../ml_models/scorer.py) (canonical schema/dim/SHA-256 validation, `RiskPolicy`, `explain_structured()`, `score_unavailable()`)
- [backend/database.py](../../backend/database.py) (`RiskAlertFeedback`, `MlModelRegistryEntry`, `DriftReportRecord`)
- [backend/main.py](../../backend/main.py) (registered `risk_router` at `/api/risk/*`)
- [backend/agent/tools/catalog.py](../../backend/agent/tools/catalog.py) (added `get_risk_policy_summary`, `get_alert_feedback_status` → **44 total**)
- [web/src/types/index.ts](../../web/src/types/index.ts) (optional `model_version` on `Transaction`)
- [web/src/components/InspectionDrawer.tsx](../../web/src/components/InspectionDrawer.tsx) (mounted `<RiskFeedbackPanel />`)
- [tests/test_phase5_planning.py](../../tests/test_phase5_planning.py) (updated exact registry count assertion `42 → 44`)
- Docs updated: `MODEL_CARD.md`, `DATA_CARD.md`, `EVALUATION.md`, `AGENT_TOOL_REGISTRY.md`, `IMPLEMENTATION_STATUS.md`, `SECURITY.md`, `ARCHITECTURE.md`.

---

## 3. Selected Model vs Rejected Alternatives

- **Deployed / Retained:** `a5c138cbc1af` (LightGBM V1, 15 features, ONNX + isotonic + TreeSHAP, SHA-256 verified in registry).
- **Best Track A Benchmark (real IEEE-CIS, NOT deployed):** LightGBM + velocity + Vesta C*/D* (`first_metric_only=True`, unweighted `binary_logloss`), `best_iter=305`, `ROC-AUC=0.8754`, `PR-AUC=0.4732` (`13.6x`), `ECE=0.0045`.
- **Best Track B Candidate (synthetic holdout, pending Redis V2 parity):** LightGBM V2 (29 features, unweighted `binary_logloss`), `best_iter=160`, `ROC-AUC=0.9303`, `PR-AUC=0.6824`, `ECE=0.0017` (Platt `brier=0.0055`, `log_loss=0.0291`).
- **Rejected:** `IsolationForest` standalone (`PR-AUC=0.1797`), `LogisticRegression` (`PR-AUC=0.3398` synthetic / `0.1111` IEEE-CIS), and `fmo=False` weighted early stopping (`best_iteration=1`).

---

## 4. Actual Verification Commands & Results

| Command | Exit | Result |
|---|---|---|
| `.\venv\Scripts\python.exe ml_models/train_ieee.py --csv data/train_transaction.csv --rich` | `0` | Real 590,540-row benchmark saved (`146.3s`); `PR-AUC` `0.2067 → 0.4732` |
| `.\venv\Scripts\python.exe -m ml_models.experiments` | `0` | Track B unseen-holdout report saved (`59.34s`); V2 unweighted `PR-AUC=0.6824` |
| Model-level latency benchmark (`p50/p95/p99`, 1 CPU thread) | `0` | `feature_v2_online`: `0.19/0.28/0.43 ms`; `onnx_cal`: `0.11/0.17/0.27 ms`; `treeshap`: `4.64/7.04/7.76 ms`; full: `4.98/7.87/17.58 ms` |
| `.\venv\Scripts\alembic.exe upgrade head --sql` & `0008:head --sql` | `0` | `CLEAN_EXIT=0 INCR_EXIT=0` (`REVOKE ALL` verified) |
| `.\venv\Scripts\python.exe -m pytest` (14 files, Phases 1–6) | `0` | **`267 passed, 1 warning in 20.32s`** (`10/10` Phase 6 tests; 1 pre-existing `AsyncMock` warning in `test_phase3_api.py`) |
| `npm --prefix web test -- --run` | `0` | **`7 passed (7)`, `60 passed (60)`** |
| `npm --prefix web run build` | `0` | `tsc --noEmit && vite build` clean (`dist/assets/index-JorjGNKC.js 1,064.35 kB | gzip: 298.58 kB`) |

---

## 5. Security Review & Unresolved Blockers

- **All safety gates remain `false`:** `AGENT_V2_PRIVATE_DATA_ENABLED`, `DOCS_REAL_UPLOADS_ENABLED`, `DOCUMENT_EXTERNAL_LLM_ENABLED`, `DE_EXECUTION_ENABLED`.
- **No auto-blocking / no untrusted pickle / no auto-promotion.**
- **Admin RBAC & tenant isolation:** `/api/risk/admin/*` requires DB-backed `require_admin`; `/api/risk/feedback` scopes by `user_id`; `0009` revokes all privileges from `finmind_agent_ro`.
- **Blocked locally:** Live PostgreSQL (`5432`), Redis (`6379`), Docker/WSL2 — live `0009` migration, feedback/drift DB integration, Redis V2 velocity parity, and end-to-end API serving latency remain **`BLOCKED`**.
- **Known limits:** Synthetic metrics do not represent real bank/UPI accuracy; `slow_drip` recall remains modest (`0.195` on Track B V2); calibration alert budgets can shift under prevalence change (`15/1k` → `38.5/1k` on Track B holdout); no fairness audit yet.

---

## 6. Suggested Git Commit Message

```text
feat(ml): fix IEEE-CIS best_iteration=1, add Phase 6 feature parity, registry, drift & risk feedback

- Root-cause & fix LightGBM early stopping (first_metric_only=True) in train_ieee.py (real PR-AUC 0.2067 -> 0.4732)
- Add shared point-in-time ml_models/features.py, RiskPolicy (no auto-blocking), LocalModelRegistry (SHA-256), monitoring.py (PSI/KS)
- Add Track B unseen-holdout experiments (V2 unweighted PR-AUC 0.6824 vs V1 0.6232); retain a5c138cbc1af pending Redis V2 parity
- Harden scorer.py with schema/dim/checksum validation, explain_structured() additivity check, and UNSCORED state
- Add Alembic 0009_phase6_ml_lifecycle, /api/risk/* endpoints, 2 read-only agent tools (44 total), RiskFeedbackPanel UI
- Pass 267/267 backend unit tests, 60/60 Vitest tests, tsc+vite build, and offline DDL for 0009
```

---

## 7. Phase Gate Recommendation

**`CONDITIONAL PASS` — GO to proceed to Phase 7 (Data Engineering & Warehouse Reliability) when explicitly requested; production release remains `NO-GO`** pending live PostgreSQL/Redis/Celery integration, CVE scans, live Groq evaluation, and Redis V2 parity.

**Stopped strictly before Phase 7.**
