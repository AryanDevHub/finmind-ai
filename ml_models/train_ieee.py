"""
train_ieee.py: benchmark the FinMind fraud pipeline on REAL data (IEEE-CIS Fraud Detection, Vesta).

Compares: logistic regression (static), LightGBM (static), LightGBM + velocity features,
and optionally (--rich) LightGBM + Vesta's engineered C*/D* columns.
Chronological split, isotonic calibration, F1 threshold chosen on the calibration split.
Does NOT touch the production model files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import sklearn
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, precision_recall_fscore_support, roc_auc_score
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "benchmarks"
SEED = 42
CAT_COLS = ["ProductCD", "card4", "card6"]
BASE_COLS = ["TransactionAmt", "hour", "day_of_week"]
VELOCITY_COLS = ["tx_count_5m", "tx_count_1h", "tx_sum_24h", "amount_to_avg_ratio"]


def load(csv: Path, nrows: int | None) -> pd.DataFrame:
    usecols = ["TransactionID", "isFraud", "TransactionDT", "TransactionAmt", "ProductCD",
               "card1", "card2", "card3", "card4", "card5", "card6", "addr1"]
    header = pd.read_csv(csv, nrows=0).columns
    usecols += [c for c in header if (c.startswith("C") and c[1:].isdigit()) or (c.startswith("D") and c[1:].isdigit())]
    df = pd.read_csv(csv, usecols=usecols, nrows=nrows)
    df = df.sort_values("TransactionDT", kind="stable").reset_index(drop=True)
    df["hour"] = ((df["TransactionDT"] // 3600) % 24).astype(int)
    df["day_of_week"] = ((df["TransactionDT"] // 86400) % 7).astype(int)
    df["uid"] = (df[["card1", "card2", "card3", "card5", "addr1"]].astype(str).agg("|".join, axis=1))
    return df


def add_velocity(df: pd.DataFrame) -> pd.DataFrame:
    """Per-uid features from PRIOR transactions only (the current one is excluded), as at serving time."""
    n = len(df)
    codes = pd.factorize(df["uid"])[0]
    order = np.lexsort((np.arange(n), df["TransactionDT"].to_numpy(), codes))
    t = df["TransactionDT"].to_numpy(float)[order]
    a = df["TransactionAmt"].to_numpy(float)[order]
    c = codes[order]
    c5, c1h, s24, ratio = np.zeros(n), np.zeros(n), np.zeros(n), np.ones(n)

    starts = np.flatnonzero(np.r_[True, c[1:] != c[:-1]])
    ends = np.r_[starts[1:], n]
    for s, e in zip(starts, ends):
        if e - s == 1:
            continue
        tt, aa = t[s:e], a[s:e]
        idx = np.arange(e - s)
        cs = np.r_[0.0, np.cumsum(aa)]
        c5[s:e] = idx - np.searchsorted(tt, tt - 300, side="left")
        c1h[s:e] = idx - np.searchsorted(tt, tt - 3600, side="left")
        lo24 = np.searchsorted(tt, tt - 86400, side="left")
        s24[s:e] = cs[idx] - cs[lo24]
        for i in range(3, e - s):
            med = np.median(aa[max(0, i - 50):i])
            ratio[s + i] = aa[i] / med if med > 0 else 1.0

    out = df.copy()
    inv = np.empty(n, dtype=int)
    inv[order] = np.arange(n)
    out["tx_count_5m"], out["tx_count_1h"], out["tx_sum_24h"], out["amount_to_avg_ratio"] = c5[inv], c1h[inv], s24[inv], ratio[inv]
    return out


CATS = {
    "ProductCD": ["C", "H", "R", "S", "W"],
    "card4": ["american express", "discover", "mastercard", "visa", "NA"],
    "card6": ["charge card", "credit", "debit", "debit or credit", "NA"],
}


def design(df: pd.DataFrame, numeric: list[str]) -> pd.DataFrame:
    """Fixed one-hot columns so train/cal/test always share the same feature set."""
    num = df[numeric].astype(float).fillna(-1.0).reset_index(drop=True)
    cols = {}
    for col, vals in CATS.items():
        arr = df[col].fillna("NA").astype(str).to_numpy()
        for v in vals:
            cols[f"{col}_{v}"] = (arr == v).astype(float)
    return pd.concat([num, pd.DataFrame(cols)], axis=1)


def ece(y: np.ndarray, p: np.ndarray, bins: int = 15) -> float:
    edges = np.quantile(p, np.linspace(0, 1, bins + 1))
    edges[-1] += 1e-9
    total, n = 0.0, len(y)
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi)
        if m.any():
            total += m.sum() / n * abs(y[m].mean() - p[m].mean())
    return float(total)


def best_f1_threshold(y: np.ndarray, p: np.ndarray) -> float:
    ts = np.unique(np.quantile(p, np.linspace(0.5, 0.9995, 400)))
    best, best_f = 0.5, -1.0
    for th in ts:
        pr, rc, f, _ = precision_recall_fscore_support(y, p >= th, average="binary", zero_division=0)
        if f > best_f:
            best, best_f = float(th), float(f)
    return best


def _sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def _recall_at_fpr(y_true: np.ndarray, scores: np.ndarray, fpr: float) -> float:
    neg = scores[y_true == 0]
    pos = scores[y_true == 1]
    if len(neg) == 0 or len(pos) == 0:
        return 0.0
    thr = float(np.quantile(neg, 1.0 - fpr))
    return float((pos >= thr).mean())


def evaluate(name: str, y_cal, p_cal_raw, y_te, p_te_raw) -> dict:
    iso = IsotonicRegression(out_of_bounds="clip").fit(p_cal_raw, y_cal)
    p_cal, p_te = iso.predict(p_cal_raw), iso.predict(p_te_raw)
    th = best_f1_threshold(y_cal, p_cal)
    pred = p_te >= th
    pr, rc, f1, _ = precision_recall_fscore_support(y_te, pred, average="binary", zero_division=0)
    prev = float(np.mean(y_te))
    pr_auc = float(average_precision_score(y_te, p_te_raw))
    raw_clipped = np.clip(p_te_raw, 1e-6, 1.0 - 1e-6)
    cal_clipped = np.clip(p_te, 1e-6, 1.0 - 1e-6)
    return {
        "model": name,
        "roc_auc": round(float(roc_auc_score(y_te, p_te_raw)), 4),
        "pr_auc": round(pr_auc, 4),
        "pr_auc_vs_prevalence": round(pr_auc / prev, 1),
        "recall_at_1pct_fpr": round(_recall_at_fpr(y_te, p_te_raw, 0.01), 4),
        "recall_at_5pct_fpr": round(_recall_at_fpr(y_te, p_te_raw, 0.05), 4),
        "alerts_per_1k": round(float(pred.mean() * 1000.0), 2),
        "log_loss_raw": round(float(log_loss(y_te, raw_clipped)), 5),
        "log_loss_calibrated": round(float(log_loss(y_te, cal_clipped)), 5),
        "brier_raw": round(float(brier_score_loss(y_te, np.clip(p_te_raw, 0, 1))), 5),
        "brier_calibrated": round(float(brier_score_loss(y_te, p_te)), 5),
        "ece_raw": round(ece(y_te, np.clip(p_te_raw, 0, 1)), 4),
        "ece_calibrated": round(ece(y_te, p_te), 4),
        "threshold": round(th, 4), "precision": round(float(pr), 4), "recall": round(float(rc), 4), "f1": round(float(f1), 4),
    }


def fit_lgbm(xtr, ytr, xes, yes, *, eval_metric: str = "average_precision", use_spw: bool = True) -> lgb.LGBMClassifier:
    """Fixed Phase 6A: always pass `first_metric_only=True` so LightGBM doesn't halt at
    iteration 1 when `scale_pos_weight` causes unweighted `binary_logloss` to rise while AP climbs.
    """
    spw = float((ytr == 0).sum() / max((ytr == 1).sum(), 1)) if use_spw else 1.0
    m = lgb.LGBMClassifier(
        n_estimators=1500, learning_rate=0.05, num_leaves=63, min_child_samples=50, subsample=0.8, subsample_freq=1,
        colsample_bytree=0.8, reg_lambda=1.0, scale_pos_weight=spw, random_state=SEED, n_jobs=-1, verbose=-1,
    )
    m.fit(xtr, ytr, eval_set=[(xes, yes)], eval_metric=eval_metric,
          callbacks=[lgb.early_stopping(100, first_metric_only=True, verbose=False)])
    return m


def run(df: pd.DataFrame, rich: bool) -> dict:
    n = len(df)
    i1, i2 = int(n * 0.70), int(n * 0.85)
    tr, cal, te = df.iloc[:i1], df.iloc[i1:i2], df.iloc[i2:]
    j = int(len(tr) * 0.8)
    core, es = tr.iloc[:j], tr.iloc[j:]
    y = lambda d: d["isFraud"].to_numpy()

    static = BASE_COLS
    with_vel = BASE_COLS + VELOCITY_COLS
    vesta = [c for c in df.columns if (c.startswith("C") or c.startswith("D")) and c[1:].isdigit()]
    results = []

    xs = {k: design(d, static) for k, d in (("core", core), ("cal", cal), ("te", te))}
    sc = StandardScaler().fit(xs["core"])
    lr = LogisticRegression(max_iter=500, class_weight="balanced").fit(sc.transform(xs["core"]), y(core))
    results.append(evaluate("Logistic regression (static)", y(cal), lr.predict_proba(sc.transform(xs["cal"]))[:, 1],
                            y(te), lr.predict_proba(sc.transform(xs["te"]))[:, 1]))

    def lgbm_row(name: str, cols: list[str], *, eval_metric: str = "average_precision", use_spw: bool = True) -> None:
        x = {k: design(d, cols) for k, d in (("core", core), ("es", es), ("cal", cal), ("te", te))}
        m = fit_lgbm(x["core"], y(core), x["es"], y(es), eval_metric=eval_metric, use_spw=use_spw)
        results.append({**evaluate(name, y(cal), m.predict_proba(x["cal"])[:, 1], y(te), m.predict_proba(x["te"])[:, 1]),
                        "best_iteration": int(m.best_iteration_ or 0),
                        "eval_metric": eval_metric,
                        "scale_pos_weight_used": use_spw})

    lgbm_row("LightGBM (static, fmo=True, spw)", static)
    lgbm_row("LightGBM + velocity (fmo=True, spw)", with_vel)
    if rich and vesta:
        lgbm_row("LightGBM + velocity + Vesta C*/D* (fmo=True, ap, spw)", with_vel + vesta, eval_metric="average_precision", use_spw=True)
        lgbm_row("LightGBM + velocity + Vesta C*/D* (fmo=True, logloss, unweighted)", with_vel + vesta, eval_metric="binary_logloss", use_spw=False)

    return {
        "dataset": "IEEE-CIS Fraud Detection (train_transaction.csv)",
        "rows": n, "fraud_rate_overall": round(float(df["isFraud"].mean()), 5),
        "fraud_rate_test": round(float(te["isFraud"].mean()), 5),
        "split": "chronological 70/15/15 (train+early-stop / calibration / test)",
        "threshold_rule": "maximise F1 on the calibration split, applied unseen to test",
        "phase6_fix": "Added first_metric_only=True to LightGBM early_stopping; previously binary_logloss degraded under scale_pos_weight causing best_iteration=1.",
        "seed": SEED,
        "versions": {"python": platform.python_version(), "lightgbm": lgb.__version__, "sklearn": sklearn.__version__, "numpy": np.__version__, "pandas": pd.__version__},
        "results": results,
    }


def to_markdown(r: dict) -> str:
    head = "| Model | best_iter | ROC-AUC | PR-AUC (x prev) | R@1%FPR | R@5%FPR | P / R / F1 | Alerts/1k | Brier raw→cal | ECE raw→cal |\n|---|---|---|---|---|---|---|---|---|---|\n"
    rows = "".join(
        f"| {m['model']} | {m.get('best_iteration', 'N/A')} | {m['roc_auc']:.4f} | {m['pr_auc']:.4f} ({m['pr_auc_vs_prevalence']}x) | "
        f"{m['recall_at_1pct_fpr']:.3f} | {m['recall_at_5pct_fpr']:.3f} | {m['precision']:.2f} / {m['recall']:.2f} / {m['f1']:.2f} | "
        f"{m['alerts_per_1k']:.1f} | {m['brier_raw']:.4f}→{m['brier_calibrated']:.4f} | {m['ece_raw']:.3f}→{m['ece_calibrated']:.4f} |\n"
        for m in r["results"]
    )
    return (f"**{r['dataset']}**, {r['rows']:,} rows, test fraud rate {r['fraud_rate_test']*100:.2f}%, "
            f"{r['split']}.\n\n{head}{rows}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", type=Path, default=HERE / "data" / "train_transaction.csv")
    ap.add_argument("--rich", action="store_true", help="also train with Vesta's engineered C*/D* columns")
    ap.add_argument("--nrows", type=int, default=None, help="read only the first N rows (quick smoke test)")
    a = ap.parse_args()
    if not a.csv.exists():
        raise SystemExit(f"Dataset not found: {a.csv}")

    t0 = time.time()
    print("hashing dataset…")
    ds_sha = _sha256_file(a.csv)
    print("loading…")
    df = load(a.csv, a.nrows)
    print(f"{len(df):,} rows; computing velocity features…")
    df = add_velocity(df)
    print("training + evaluating…")
    r = run(df, a.rich)
    r["dataset_sha256"] = ds_sha
    r["runtime_seconds"] = round(time.time() - t0, 1)

    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / "ieee_cis_metrics.json").write_text(json.dumps(r, indent=2))
    md = to_markdown(r)
    (OUT_DIR / "ieee_cis_results.md").write_text(md)
    print("\n" + md)
    print(f"saved to {OUT_DIR}")


if __name__ == "__main__":
    main()
