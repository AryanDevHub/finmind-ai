# ADR-0007: Fraud ML Lifecycle, Feature Parity & Lightweight Registry

- **Status:** Accepted
- **Date:** 2026-12-31
- **Phase:** 6 — Advanced Fraud Detection, Explainable ML & Model Lifecycle

## Context
Phase 0–5 identified several ML engineering gaps:
1. All three LightGBM models in `ml_models/benchmarks/ieee_cis_metrics.json` stopped at `best_iteration=1`.
2. Training (`train_fraud_model.py`) and fallback serving (`scorer.py`) disagreed on `cat_Salary` and boundary-timestamp windowing.
3. No versioned artifact registry, SHA-256 integrity checks, cost-sensitive decision policy layer, drift monitoring, or user risk-feedback loop existed.
4. `mlflow`, `evidently`, and `xgboost` are not installed locally.

## Decisions
1. **Keep LightGBM + scikit-learn + ONNX Runtime** — no deep learning frameworks, no MLflow server, and no heavy Evidently install.
2. **Fix LightGBM early stopping** — pass `first_metric_only=True` in `train_ieee.py` and benchmark unweighted `binary_logloss` alongside `scale_pos_weight`.
3. **Single shared feature contract (`ml_models/features.py`)** — canonical 9 expense categories (removing `cat_Salary` mismatch) and strictly causal `t_prev < t_curr` windows verified by automated batch-vs-online parity tests.
4. **Separate probability from policy (`ml_models/policy.py`)** — explicit `UNSCORED` state when unavailable, configurable alert budget, and hard invariant prohibiting automated real-money blocking (`auto_block_enabled=False`).
5. **Manifest-based local artifact registry (`ml_models/registry.py`)** — JSON manifest with SHA-256 checksums, `candidate → validated → active → archived` lifecycle, explicit promotion/rollback, and zero untrusted pickle/joblib loading.
6. **Retain deployed artifact `a5c138cbc1af` until Redis V2 parity** — Track B's unweighted 29-feature LightGBM V2 clearly outperformed V1 on the unseen synthetic holdout, but production serving remains on `a5c138cbc1af` until `backend/velocity.py` Lua scripts are extended and verified against live Redis.
7. **Pure NumPy/SciPy drift monitoring (`ml_models/monitoring.py`)** — PSI + KS statistic separating data drift from model performance degradation (never reports precision/recall without ground-truth labels).

## Consequences
- Zero new runtime dependencies added; full Phase 6 verification executes deterministically on CPU.
- Live PostgreSQL persistence for feedback/drift and live Redis velocity V2 parity remain gated until Docker/PG/Redis CI executes.
