# FinMind AI — Fraud Detection Architecture (Phase 6)

> Last updated: **2026-12-31** · Decision: [ADR-0007](DECISIONS/0007-fraud-ml-lifecycle-architecture.md)
> **Scope Notice:** Advisory risk-detection prototype only. Automated real-money blocking (`auto_block_enabled`) is hard-disabled in `ml_models/policy.py`.

## 1. End-to-End Pipeline

1. **Shared feature contract (`ml_models/features.py`):** Canonical 9 expense categories (`Food`, `Transport`, `Shopping`, `Entertainment`, `Bills`, `Health`, `Education`, `Investment`, `Other` — `Salary` excluded). Strictly causal point-in-time windows (`t_prev < t_curr`).
   - `v1.0` (15 features): deployed artifact `a5c138cbc1af` (matches current Redis `VelocityStore`).
   - `v2.0` (29 features): expanded multi-window velocity (`5m`, `1h`, `24h`, `7d`), robust MAD z-score, category median ratio, category familiarity, cyclical hour, `log_seconds_since_prev`, prior history length, and explicit `is_cold_start`.
2. **Inference & Explainability (`ml_models/scorer.py`):**
   - Validates feature schema version, ONNX input dim, LightGBM feature count, and registry SHA-256 checksums on startup.
   - Probability inference via ONNX Runtime (`CPUExecutionProvider`, 1 thread) + isotonic calibration (`np.interp`).
   - Explanations via LightGBM native TreeSHAP (`pred_contrib=True`) with `explain_structured()` returning `base_value`, `raw_margin`, `additivity_diff`, and explicit non-causal log-odds disclaimer.
   - Exposes `score_unavailable()` returning explicit `risk_level="UNSCORED"` (never disguised as safe `LOW`).
3. **Versioned Risk Policy (`ml_models/policy.py`):** Separates calibrated probability from operational tiers (`LOW`/`informational`, `MEDIUM`/`review_required`, `HIGH`/`high_risk_alert`, `CRITICAL`/`high_risk_alert`, `UNSCORED`/`scoring_unavailable`).
4. **Artifact Registry (`ml_models/registry.py`):** Manifest-based local registry (`ml_models/registry/manifest.json`) supporting `candidate → validated → active → archived`, SHA-256 verification, controlled promotion, and rollback.
5. **User Feedback & Admin APIs (`backend/risk_router.py`):**
   - `GET /api/risk/policy` — authenticated advisory policy metadata.
   - `POST /api/risk/feedback` & `GET /api/risk/feedback` — tenant-scoped review feedback (`recognized`, `unrecognized`, `false_alert`, `needs_review`, `unresolved`); preserves `model_version` & `fraud_score`; never auto-retrains.
   - `GET /api/risk/admin/registry` & `GET /api/risk/admin/drift` — fresh DB-backed `require_admin`.
6. **Frontend Workspace:** `RiskFeedbackPanel.tsx` mounted inside `InspectionDrawer.tsx` with advisory wording, model version display, and non-blocking feedback controls.
