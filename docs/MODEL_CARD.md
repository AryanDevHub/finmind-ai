# FinMind AI — Model Card

> Last verified against repository artifacts: **2026-12-31**

## 1. Deployed In-App Fraud Model (`ml_models/fraud_model.onnx` + `lgbm_booster.txt`)

- **Model version:** `a5c138cbc1af` (from `ml_models/model_metrics.json`)
- **Algorithm:** LightGBM binary classifier exported to ONNX Runtime for probability inference, post-hoc **isotonic regression** calibration (`calibrator.json`), and LightGBM native TreeSHAP (`pred_contrib=True`) for per-transaction factor attribution.
- **Intended use:** Advisory risk scoring of **bank-synced transactions** and simulated payment previews inside FinMind AI. Scores on manually typed transactions are informational risk estimates only.
- **Prohibited uses:** Automated real-money blocking, credit underwriting, insurance pricing, employment screening, or account closure without human review.

### Input Features (15 total)
- Numeric & temporal: `amount`, `hour`, `day_of_week`, `tx_count_5m`, `tx_sum_24h`, `amount_to_avg_ratio`
- One-hot categories: `cat_Food`, `cat_Transport`, `cat_Shopping`, `cat_Entertainment`, `cat_Bills`, `cat_Health`, `cat_Education`, `cat_Investment`, `cat_Other`

### Training Data & Split
- **Source:** Synthetic behavioural simulation (`ml_models/train_fraud_model.py`), 362,235 rows, 2,000 simulated users over 60 days (`seed=42`), overall fraud rate `0.00513`.
- **Split:** Chronological 70/15/15 (`train_core=202,851`, `early_stop=50,713`, `calibration=54,335`, `test=54,336`).
- **Thresholds (calibrated):** `medium=0.040179`, `high=0.080357`, `critical=0.258065`.

### Reported Metrics (Simulated Test Set — NOT Real-World Accuracy)
| Metric | Value |
|---|---|
| ROC-AUC | `0.8786` |
| PR-AUC (vs prevalence `0.00436`) | `0.377` (`0.2826` static-only ablation) |
| Brier score (raw → calibrated) | `0.033986` → `0.003031` |
| ECE (raw → calibrated) | `0.09711` → `0.00064` |
| At flag threshold (`precision` / `recall`) | `0.4059` / `0.4641` (`tp=110`, `fp=161`, `fn=127`) |
| Recall by simulated attack type | `card_testing=0.933`, `account_takeover=0.611`, `spree=0.10`, `slow_drip=0.034` |
| Expected cost (`model` vs `flag_nothing`) | `508,376.69` vs `869,824.04` |
| ONNX parity diff (`p99.9` / `max` / `>1e-4`) | `4.45e-07` / `0.0168` / `6 / 54,336` rows |
| Single-row latency (`p50` / `p99`, model-level) | ONNX `0.009 ms` / `0.013 ms`; TreeSHAP `1.143 ms` / `1.275 ms` |

> **Important Note on Explanations:** TreeSHAP contributions are computed in **log-odds of the uncalibrated model**. They rank contributing features; they are not calibrated probability deltas.

---

## 2. Real-Data Benchmark — Track A (`ml_models/benchmarks/ieee_cis_metrics.json`)

- **Dataset:** IEEE-CIS Fraud Detection (`train_transaction.csv`, 590,540 rows, SHA-256 `382bf49d1e7d9d8f5c326c1a6d80ad608a36a7a0d1a13bf4192910f0b3fb6e90`, test fraud rate `3.48%`).
- **Split:** Chronological 70/15/15; F1-optimal threshold selected on calibration split, evaluated unseen on test.

| Model | `best_iter` | ROC-AUC | PR-AUC (x prev) | R@1%FPR | R@5%FPR | P / R / F1 | ECE (raw → cal) |
|---|---|---|---|---|---|---|---|
| *(Archived broken)* LightGBM + vel + Vesta (`fmo=False`) | `1` | `0.8255` | `0.2067` (`5.9x`) | — | — | `0.33 / 0.39 / 0.36` | `0.034 → 0.0111` |
| Logistic regression (static) | N/A | `0.7413` | `0.1111` (`3.2x`) | `0.069` | `0.245` | `0.13 / 0.27 / 0.18` | `0.382 → 0.0046` |
| LightGBM (static, `fmo=True`, `spw`) | `117` | `0.7510` | `0.1274` (`3.7x`) | `0.089` | `0.286` | `0.18 / 0.28 / 0.22` | `0.328 → 0.0044` |
| LightGBM + velocity (`fmo=True`, `spw`) | `112` | `0.7650` | `0.1341` (`3.9x`) | `0.090` | `0.309` | `0.18 / 0.32 / 0.23` | `0.318 → 0.0033` |
| LightGBM + velocity + Vesta C*/D* (`fmo=True`, `ap`, `spw`) | `287` | `0.8688` | `0.4618` (`13.3x`) | `0.397` | `0.562` | `0.47 / 0.44 / 0.45` | `0.159 → 0.0038` |
| **LightGBM + velocity + Vesta C*/D* (`fmo=True`, `logloss`, unweighted)** | **`305`** | **`0.8754`** | **`0.4732`** (**`13.6x prev`**) | **`0.403`** | **`0.586`** | **`0.50 / 0.45 / 0.47`** | **`0.005 → 0.0045`** |

### Phase 6 Resolution of `best_iteration=1` Anomaly
Diagnosed & fixed: `train_ieee.py` left `first_metric_only=False`, so LightGBM checked both `average_precision` and unweighted `binary_logloss`. Under `scale_pos_weight=28.58`, `binary_logloss` worsened from iteration 1 onward (`0.15116 → 0.15172 → 0.17173`), halting training after tree #1. Passing `first_metric_only=True` restored convergence (`best_iteration=287`, PR-AUC `0.4618`), and unweighted `binary_logloss` reached PR-AUC **`0.4732`** (**`2.29x` / `+128.9%` relative** vs `0.2067`; **`13.6x prev`** = `PR-AUC ÷ test prevalence` `0.4732 / 0.0348`). See [ML_EXPERIMENTS.md](ML_EXPERIMENTS.md) for Track B (V2 29-feature synthetic holdout) and [ML_MONITORING.md](ML_MONITORING.md) for drift/feedback governance.

---

## 3. Auxiliary Models

- **Transaction Embeddings:** `sentence-transformers/all-MiniLM-L6-v2` (384-d cosine, HNSW index in Postgres/pgvector). Text only (`description`, `merchant`, `category`); never amounts or dates.
- **Anomaly Detection (`backend/analytics.py`):** Per-user `IsolationForest` (`N >= 100`, `contamination=0.02`) or robust MAD z-score (`10 <= N < 100`, threshold `3.5`); `N < 10` returns `insufficient_data`.
- **Forecasting (`backend/analytics.py`):** Weekly `AutoARIMA` (`statsforecast`), 4-week horizon, 80%/95% intervals (conformal if `>= 20` weeks, Gaussian parametric for `12–19` weeks, none below `12` weeks).
- **AI Advisor LLM:** Groq (`openai/gpt-oss-120b` default in `settings.py`). Not used for authoritative arithmetic.

## 4. Known Limitations

- In-app fraud model is trained on simulated data; real-world Indian UPI/card accuracy is **unverified**.
- Slow-drip (`0.034`) and spree (`0.10`) attacks are largely missed.
- No fairness, demographic parity, or bias audit has been conducted.
- ONNX parity shows 6 rows out of 54,336 with `abs_diff > 1e-4` (max `0.0168`) — investigate in Phase 6.
- No automated drift detection or scheduled recalibration pipeline exists yet.
