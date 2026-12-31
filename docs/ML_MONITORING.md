# FinMind AI — ML Monitoring & Feedback Lifecycle (Phase 6)

> Last updated: **2026-12-31** · Module: [`ml_models/monitoring.py`](../ml_models/monitoring.py) · DB: Alembic `0009_phase6_ml_lifecycle`

## 1. Drift Indicators (Pure NumPy/SciPy — No Evidently Required)

| Indicator | Metric | Threshold | Meaning |
|---|---|---|---|
| Numeric feature shift | PSI (reference quantile bins) + 2-sample KS test | `0.10` minor / `0.25` major | Input distribution shift |
| Missing-feature rate | Fraction non-finite in current window | Reported per feature | Data pipeline / upstream issue |
| Score distribution shift | Score PSI (`reference_scores` vs `current_scores`) | `0.25` major | Output score distribution change |
| Alert rate shift | `mean(score >= flag_threshold)` ref vs current | Reported side-by-side | Review-queue load shift |
| Unknown category / cold-start share | Optional window metadata | Reported honestly | Coverage / onboarding shift |
| Minimum sample guard | `min_samples=100` (default) | Returns `insufficient_data` | Prevents noisy alerts on tiny windows |

## 2. Strict Separation of Data Drift vs Performance Degradation

- `DriftReport.labels_available` defaults to `False`.
- Without trustworthy ground-truth fraud labels, precision and recall are **never** fabricated or inferred from PSI/KS.
- Input shift does **not** prove concept drift or degraded fraud recall.

## 3. User Risk Feedback Loop

- Stored in `risk_alert_feedback` (tenant-scoped, unique per `(user_id, transaction_id)`).
- Preserves `model_version`, `fraud_score`, and `risk_level` at feedback time.
- Statuses: `recognized`, `unrecognized`, `false_alert`, `needs_review`, `unresolved`.
- Treated as **potentially noisy human input** — never auto-labels confirmed fraud, never auto-retrains, and never auto-promotes models.
- Admin monitoring endpoints (`/api/risk/admin/registry`, `/api/risk/admin/drift`) require fresh DB-backed `require_admin`.
