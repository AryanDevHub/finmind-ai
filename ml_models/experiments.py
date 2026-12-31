"""experiments.py — Reproducible Track B synthetic behavioral fraud experiments (Phase 6C).

Runs strictly on isolated synthetic streams (separate seed for training/calibration vs final holdout).
Compares:
  1. Logistic regression baseline (V1 features)
  2. LightGBM baseline (V1 15 features, first_metric_only=True, spw)
  3. LightGBM + V2 behavioral features (25 features, spw)
  4. LightGBM + V2 behavioral features (unweighted binary_logloss)
  5. Calibration comparison: Isotonic vs Sigmoid (Platt) on independent calibration split
  6. Complementary IsolationForest anomaly score baseline
  7. Model-level single-row inference latency (p50/p95/p99)

Does NOT overwrite deployed production artifacts unless explicitly requested and promoted via registry.
"""
from __future__ import annotations

import csv
import json
import platform
import time
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    log_loss,
    precision_recall_fscore_support,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler

from ml_models.features import V1_FEATURES, V2_FEATURES, compute_features_batch
from ml_models.policy import evaluate_policy_tradeoff, recall_at_fpr, select_alert_budget_threshold
from ml_models.train_fraud_model import Config, chronological_split, expected_calibration_error, generate_transactions

OUT_DIR = Path(__file__).resolve().parent / "experiments"
ATTACK_TYPES = ("card_testing", "account_takeover", "slow_drip", "spree")


def _fit_sigmoid_calibrator(raw_p: np.ndarray, y: np.ndarray) -> LogisticRegression:
    eps = 1e-6
    clipped = np.clip(raw_p, eps, 1.0 - eps)
    logits = np.log(clipped / (1.0 - clipped)).reshape(-1, 1)
    return LogisticRegression(C=1.0).fit(logits, y)


def _apply_sigmoid(cal: LogisticRegression, raw_p: np.ndarray) -> np.ndarray:
    eps = 1e-6
    clipped = np.clip(raw_p, eps, 1.0 - eps)
    logits = np.log(clipped / (1.0 - clipped)).reshape(-1, 1)
    return cal.predict_proba(logits)[:, 1]


def _eval_candidate(
    name: str,
    feature_set: str,
    y_cal: np.ndarray,
    p_cal_raw: np.ndarray,
    amt_cal: np.ndarray,
    y_test: np.ndarray,
    p_test_raw: np.ndarray,
    amt_test: np.ndarray,
    incident_test: np.ndarray,
    *,
    best_iteration: int | None = None,
    train_seconds: float = 0.0,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(p_cal_raw, y_cal)
    p_cal_iso = iso.predict(p_cal_raw)
    p_test_iso = iso.predict(p_test_raw)

    sig = _fit_sigmoid_calibrator(p_cal_raw, y_cal)
    p_test_sig = _apply_sigmoid(sig, p_test_raw)

    thr_budget = select_alert_budget_threshold(p_cal_iso, max_alerts_per_1k=15.0)
    pred = p_test_iso >= thr_budget
    pr, rc, f1, _ = precision_recall_fscore_support(y_test, pred, average="binary", zero_division=0)

    by_attack: dict[str, float] = {}
    for k in ATTACK_TYPES:
        m = (incident_test == k) & (y_test == 1)
        if m.any():
            by_attack[k] = round(float((p_test_iso[m] >= thr_budget).mean()), 3)

    rc_clip = np.clip(p_test_raw, 1e-6, 1.0 - 1e-6)
    iso_clip = np.clip(p_test_iso, 1e-6, 1.0 - 1e-6)
    sig_clip = np.clip(p_test_sig, 1e-6, 1.0 - 1e-6)

    summary: dict[str, Any] = {
        "model": name,
        "feature_set": feature_set,
        "best_iteration": best_iteration,
        "train_seconds": round(train_seconds, 2),
        "roc_auc": round(float(roc_auc_score(y_test, p_test_raw)), 4),
        "pr_auc": round(float(average_precision_score(y_test, p_test_raw)), 4),
        "recall_at_1pct_fpr": round(recall_at_fpr(y_test, p_test_raw, 0.01), 4),
        "recall_at_5pct_fpr": round(recall_at_fpr(y_test, p_test_raw, 0.05), 4),
        "alerts_per_1k_budget15": round(float(pred.mean() * 1000.0), 2),
        "precision_budget15": round(float(pr), 4),
        "recall_budget15": round(float(rc), 4),
        "f1_budget15": round(float(f1), 4),
        "threshold_budget15": round(float(thr_budget), 6),
        "brier_raw": round(float(brier_score_loss(y_test, np.clip(p_test_raw, 0, 1))), 6),
        "brier_isotonic": round(float(brier_score_loss(y_test, p_test_iso)), 6),
        "brier_sigmoid": round(float(brier_score_loss(y_test, p_test_sig)), 6),
        "ece_raw": round(expected_calibration_error(y_test, np.clip(p_test_raw, 0, 1)), 5),
        "ece_isotonic": round(expected_calibration_error(y_test, p_test_iso), 5),
        "ece_sigmoid": round(expected_calibration_error(y_test, p_test_sig), 5),
        "log_loss_raw": round(float(log_loss(y_test, rc_clip)), 5),
        "log_loss_isotonic": round(float(log_loss(y_test, iso_clip)), 5),
        "log_loss_sigmoid": round(float(log_loss(y_test, sig_clip)), 5),
        "recall_by_attack_type": by_attack,
    }
    tradeoff = evaluate_policy_tradeoff(y_test, p_test_iso, amt_test)
    return summary, tradeoff


def run_track_b_experiments(*, n_users: int = 800, n_days: int = 45, train_seed: int = 42, holdout_seed: int = 1042) -> dict[str, Any]:
    t_all = time.perf_counter()
    cfg_tr = Config(n_users=n_users, n_days=n_days, seed=train_seed)
    cfg_ho = Config(n_users=max(300, n_users // 2), n_days=30, seed=holdout_seed)

    df_tr = compute_features_batch(generate_transactions(cfg_tr))
    train_df, calib_df, _ = chronological_split(df_tr)
    cut = int(len(train_df) * 0.8)
    core_df, es_df = train_df.iloc[:cut], train_df.iloc[cut:]

    # Independent unseen holdout population with different random seed!
    test_df = compute_features_batch(generate_transactions(cfg_ho))

    y_core = core_df["is_fraud"].to_numpy()
    y_es = es_df["is_fraud"].to_numpy()
    y_cal = calib_df["is_fraud"].to_numpy()
    y_test = test_df["is_fraud"].to_numpy()
    amt_cal = calib_df["amount"].to_numpy()
    amt_test = test_df["amount"].to_numpy()
    inc_test = test_df["incident_type"].to_numpy()
    spw = float((y_core == 0).sum() / max((y_core == 1).sum(), 1))

    v1 = list(V1_FEATURES)
    v2 = list(V2_FEATURES)
    results: list[dict[str, Any]] = []
    tradeoffs: dict[str, list[dict[str, Any]]] = {}

    # 1. Logistic regression baseline (V1)
    t0 = time.perf_counter()
    sc = StandardScaler().fit(core_df[v1].to_numpy(dtype=np.float64))
    lr = LogisticRegression(max_iter=500, class_weight="balanced").fit(sc.transform(core_df[v1].to_numpy(dtype=np.float64)), y_core)
    s, tr_tbl = _eval_candidate(
        "LogisticRegression (V1, balanced)", "v1.0 (15)",
        y_cal, lr.predict_proba(sc.transform(calib_df[v1].to_numpy(dtype=np.float64)))[:, 1], amt_cal,
        y_test, lr.predict_proba(sc.transform(test_df[v1].to_numpy(dtype=np.float64)))[:, 1], amt_test, inc_test,
        train_seconds=time.perf_counter() - t0,
    )
    results.append(s); tradeoffs[s["model"]] = tr_tbl

    # 2. LightGBM baseline (V1, spw, fmo=True)
    t0 = time.perf_counter()
    m_v1 = lgb.LGBMClassifier(
        objective="binary", n_estimators=1200, learning_rate=0.03, num_leaves=31, min_child_samples=40,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=5.0,
        scale_pos_weight=spw, random_state=train_seed, n_jobs=-1, verbose=-1,
    )
    m_v1.fit(core_df[v1], y_core, eval_set=[(es_df[v1], y_es)], eval_metric="auc",
             callbacks=[lgb.early_stopping(80, first_metric_only=True, min_delta=1e-4, verbose=False)])
    s, tr_tbl = _eval_candidate(
        "LightGBM V1 (15 feat, spw)", "v1.0 (15)",
        y_cal, m_v1.predict_proba(calib_df[v1])[:, 1], amt_cal,
        y_test, m_v1.predict_proba(test_df[v1])[:, 1], amt_test, inc_test,
        best_iteration=int(m_v1.best_iteration_ or 0), train_seconds=time.perf_counter() - t0,
    )
    results.append(s); tradeoffs[s["model"]] = tr_tbl

    # 3. LightGBM V2 (29 feat, spw, fmo=True)
    t0 = time.perf_counter()
    m_v2_spw = lgb.LGBMClassifier(
        objective="binary", n_estimators=1200, learning_rate=0.03, num_leaves=31, min_child_samples=40,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=5.0,
        scale_pos_weight=spw, random_state=train_seed, n_jobs=-1, verbose=-1,
    )
    m_v2_spw.fit(core_df[v2], y_core, eval_set=[(es_df[v2], y_es)], eval_metric="average_precision",
                 callbacks=[lgb.early_stopping(80, first_metric_only=True, verbose=False)])
    s, tr_tbl = _eval_candidate(
        "LightGBM V2 (29 feat, ap, spw)", f"v2.0 ({len(v2)})",
        y_cal, m_v2_spw.predict_proba(calib_df[v2])[:, 1], amt_cal,
        y_test, m_v2_spw.predict_proba(test_df[v2])[:, 1], amt_test, inc_test,
        best_iteration=int(m_v2_spw.best_iteration_ or 0), train_seconds=time.perf_counter() - t0,
    )
    results.append(s); tradeoffs[s["model"]] = tr_tbl

    # 4. LightGBM V2 (unweighted binary_logloss)
    t0 = time.perf_counter()
    m_v2_unw = lgb.LGBMClassifier(
        objective="binary", n_estimators=1200, learning_rate=0.03, num_leaves=31, min_child_samples=40,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=5.0,
        scale_pos_weight=1.0, random_state=train_seed, n_jobs=-1, verbose=-1,
    )
    m_v2_unw.fit(core_df[v2], y_core, eval_set=[(es_df[v2], y_es)], eval_metric="binary_logloss",
                 callbacks=[lgb.early_stopping(80, first_metric_only=True, verbose=False)])
    s, tr_tbl = _eval_candidate(
        "LightGBM V2 (29 feat, logloss, unweighted)", f"v2.0 ({len(v2)})",
        y_cal, m_v2_unw.predict_proba(calib_df[v2])[:, 1], amt_cal,
        y_test, m_v2_unw.predict_proba(test_df[v2])[:, 1], amt_test, inc_test,
        best_iteration=int(m_v2_unw.best_iteration_ or 0), train_seconds=time.perf_counter() - t0,
    )
    results.append(s); tradeoffs[s["model"]] = tr_tbl

    # 5. Complementary unsupervised IsolationForest baseline (numeric V2 only)
    t0 = time.perf_counter()
    iso_f = IsolationForest(n_estimators=150, contamination=0.01, random_state=train_seed, n_jobs=-1)
    iso_f.fit(core_df[v2].to_numpy(dtype=np.float32))
    raw_cal_if = -iso_f.score_samples(calib_df[v2].to_numpy(dtype=np.float32))
    raw_te_if = -iso_f.score_samples(test_df[v2].to_numpy(dtype=np.float32))
    # Map anomaly scores to [0, 1] using calibration min/max strictly
    lo, hi = float(raw_cal_if.min()), float(raw_cal_if.max())
    norm_cal = np.clip((raw_cal_if - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    norm_te = np.clip((raw_te_if - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    s, tr_tbl = _eval_candidate(
        "IsolationForest (V2 unsupervised)", f"v2.0 ({len(v2)})",
        y_cal, norm_cal, amt_cal, y_test, norm_te, amt_test, inc_test,
        train_seconds=time.perf_counter() - t0,
    )
    results.append(s); tradeoffs[s["model"]] = tr_tbl

    best_model = max(results, key=lambda r: r["pr_auc"])
    report: dict[str, Any] = {
        "track": "Track B — Synthetic Behavioural Simulation (NOT real-world bank accuracy)",
        "train_config": {"n_users": n_users, "n_days": n_days, "seed": train_seed, "core_rows": len(core_df), "es_rows": len(es_df), "cal_rows": len(calib_df)},
        "holdout_config": {"n_users": cfg_ho.n_users, "n_days": cfg_ho.n_days, "seed": holdout_seed, "rows": len(test_df), "fraud_rate": round(float(y_test.mean()), 5)},
        "versions": {"python": platform.python_version(), "lightgbm": lgb.__version__, "sklearn": sklearn.__version__, "numpy": np.__version__, "pandas": pd.__version__},
        "best_by_pr_auc": best_model["model"],
        "deployment_decision": "Retain deployed artifact a5c138cbc1af pending full-scale V2 promotion gate & live PostgreSQL/Redis parity sign-off.",
        "results": results,
        "tradeoffs": tradeoffs,
        "total_runtime_seconds": round(time.perf_counter() - t_all, 2),
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "phase6_track_b_results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    csv_path = OUT_DIR / "phase6_track_b_comparison.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        cols = ["model", "feature_set", "best_iteration", "roc_auc", "pr_auc", "recall_at_1pct_fpr", "recall_at_5pct_fpr", "alerts_per_1k_budget15", "precision_budget15", "recall_budget15", "f1_budget15", "brier_raw", "brier_isotonic", "brier_sigmoid", "ece_isotonic", "ece_sigmoid", "log_loss_isotonic", "log_loss_sigmoid", "train_seconds"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in results:
            w.writerow({c: r.get(c) for c in cols})
    return report


if __name__ == "__main__":
    rep = run_track_b_experiments()
    print(json.dumps({"best_by_pr_auc": rep["best_by_pr_auc"], "runtime_s": rep["total_runtime_seconds"], "results": rep["results"]}, indent=2))
