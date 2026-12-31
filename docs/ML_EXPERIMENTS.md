# FinMind AI — ML Experiments & Root-Cause Investigation (Phase 6)

> Last updated: **2026-12-31** · **Track A (real IEEE-CIS) and Track B (synthetic simulation) are strictly separated and NEVER merged.**

## 1. Root Cause of the IEEE-CIS `best_iteration=1` Anomaly

Original `ml_models/train_ieee.py` passed `eval_metric="average_precision"` with `lgb.early_stopping(100, verbose=False)` (**leaving `first_metric_only=False`**, LightGBM's default).

Because `objective="binary"` automatically appends unweighted **`binary_logloss`** as a second metric, LightGBM required **both** metrics to improve simultaneously. Under `scale_pos_weight=28.58`, each boosting round after iteration 1 pushed predicted logits upward — so **`average_precision` climbed strongly** (`0.33505 → 0.38572 → 0.41446`) while **unweighted `binary_logloss` degraded monotonically** (`0.15116 → 0.15172 → 0.17173`). Training halted at tree #1 (`p_std=0.02348`).

Original broken artifacts archived at:
- `ml_models/benchmarks/ieee_cis_baseline_v1_best_iter_1.json`
- `ml_models/benchmarks/ieee_cis_baseline_v1_best_iter_1.md`

---

## 2. Track A — Real Data (IEEE-CIS `train_transaction.csv`, 590,540 rows)

- **SHA-256:** `382bf49d1e7d9d8f5c326c1a6d80ad608a36a7a0d1a13bf4192910f0b3fb6e90`
- **Split:** Chronological 70/15/15 (`test` fraud rate `3.48%`); threshold selected on calibration split (max F1), applied unseen to test.
- **Versions:** Python `3.13.2`, LightGBM `4.6.0`, scikit-learn `1.9.0`, NumPy `2.4.6`, pandas `2.3.3` · runtime `146.3 s`.
- **Full JSON:** `ml_models/benchmarks/ieee_cis_metrics.json`

| Model | `best_iter` | ROC-AUC | PR-AUC (÷ prev) | R@1%FPR | R@5%FPR | P / R / F1 | Alerts/1k | Brier raw→cal | ECE raw→cal |
|---|---|---|---|---|---|---|---|---|---|
| *(Archived broken)* LightGBM + vel + Vesta (`fmo=False`) | `1` | `0.8255` | `0.2067` (`5.9x prev`) | — | — | `0.33 / 0.39 / 0.36` | — | `0.0320→0.0311` | `0.034→0.0111` |
| Logistic regression (static) | N/A | `0.7413` | `0.1111` (`3.2x prev`) | `0.069` | `0.245` | `0.13 / 0.27 / 0.18` | `72.3` | `0.1938→0.0322` | `0.382→0.0046` |
| LightGBM (static, `fmo=True`, `spw`) | `117` | `0.7510` | `0.1274` (`3.7x prev`) | `0.089` | `0.286` | `0.18 / 0.28 / 0.22` | `54.8` | `0.1666→0.0321` | `0.328→0.0044` |
| LightGBM + velocity (`fmo=True`, `spw`) | `112` | `0.7650` | `0.1341` (`3.9x prev`) | `0.090` | `0.309` | `0.18 / 0.32 / 0.23` | `62.7` | `0.1616→0.0319` | `0.318→0.0033` |
| LightGBM + velocity + Vesta C*/D* (`fmo=True`, `ap`, `spw`) | `287` | `0.8688` | `0.4618` (`13.3x prev`) | `0.397` | `0.562` | `0.47 / 0.44 / 0.45` | `33.1` | `0.0767→0.0239` | `0.159→0.0038` |
| **LightGBM + velocity + Vesta C*/D* (`fmo=True`, `logloss`, unweighted)** | **`305`** | **`0.8754`** | **`0.4732`** (**`13.6x prev`**) | **`0.403`** | **`0.586`** | **`0.50 / 0.45 / 0.47`** | **`31.5`** | **`0.0237→0.0239`** | **`0.005→0.0045`** |

**Finding:** Fixing `first_metric_only=True` lifted real-data PR-AUC from **`0.2067` → `0.4618`** (**`2.23x`**, **`+123.4%`** relative improvement), and switching to unweighted `binary_logloss` further lifted PR-AUC from **`0.2067` → `0.4732`** (**`2.29x`**, **`+128.9%`** relative improvement) with raw `ECE=0.0048`. *(Denominator note: `13.6x prev` denotes `PR-AUC ÷ test class prevalence` = `0.4732 / 0.0348`, NOT the before/after improvement ratio.)*

---

## 3. Track B — Synthetic Behavioural Simulation (Unseen Holdout `seed=1042`)

- **Train / Cal:** `n_users=800, n_days=45, seed=42` · **Holdout:** `n_users=400, n_days=30, seed=1042` · runtime `59.34 s`.
- **Full JSON / CSV:** `ml_models/experiments/phase6_track_b_results.json`, `phase6_track_b_comparison.csv`
- **Disclaimer:** Synthetic metrics are **NOT** real-world bank/UPI accuracy.

| Model | `best_iter` | ROC-AUC | PR-AUC | R@1%FPR | R@5%FPR | `card_test` | `acct_takeover` | `slow_drip` | `spree` | Brier iso / sig | ECE iso / sig | LogLoss iso / sig |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| LogisticRegression (V1, balanced) | N/A | `0.8603` | `0.3398` | `0.4934` | `0.6322` | `0.809` | `0.553` | `0.026` | `0.250` | `0.0108 / 0.0112` | `0.0080 / 0.0082` | `0.0522 / 0.0540` |
| LightGBM V1 (15 feat, `spw`) | `345` | `0.9132` | `0.6232` | `0.6718` | `0.7335` | `0.948` | `0.632` | `0.104` | `0.295` | `0.0063 / 0.0068` | `0.0045 / 0.0050` | `0.0348 / 0.0352` |
| LightGBM V2 (29 feat, `ap`, `spw`) | `748` | `0.9193` | `0.6523` | `0.6982` | `0.7863` | `0.962` | `0.763` | `0.052` | `0.614` | `0.0058 / 0.0058` | `0.0026 / 0.0027` | `0.0321 / 0.0312` |
| **LightGBM V2 (29 feat, `logloss`, unweighted)** | **`160`** | **`0.9303`** | **`0.6824`** | **`0.7511`** | **`0.8238`** | **`0.972`** | **`0.868`** | **`0.195`** | **`0.636`** | **`0.0056 / 0.0055`** | **`0.0017 / 0.0018`** | **`0.0315 / 0.0291`** |
| IsolationForest (V2 unsupervised) | N/A | `0.8664` | `0.1797` | `0.2621` | `0.6211` | `0.389` | `0.500` | `0.052` | `0.341` | `0.0118 / 0.0119` | `0.0095 / 0.0096` | `0.0627 / 0.0612` |

### Honest Trade-Offs & Deployment Decision
- **Alert-budget shift observed:** Although `threshold_budget15` targeted `15` alerts/1k on the calibration split, holdout alert volume rose to `38.53/1k` due to isotonic step ties and higher holdout fraud rate — highlighting why calibration-set alert budgets must be monitored continuously post-deployment.
- **Calibration:** Sigmoid (Platt) slightly outperformed Isotonic on Brier (`0.005537` vs `0.005643`) and log loss (`0.02909` vs `0.03154`) for the unweighted V2 model.
- **Rejected for production swap right now:** Deployed artifact `a5c138cbc1af` (V1, 15 features) is **intentionally retained** until `backend/velocity.py` Lua scripts are extended to serve V2's 29 features with verified live Redis parity.
