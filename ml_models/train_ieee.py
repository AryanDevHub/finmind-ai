"""
train_ieee.py: benchmark the FinMind fraud pipeline on REAL data (IEEE-CIS Fraud Detection, Vesta).

Compares: logistic regression (static), LightGBM (static), LightGBM + velocity features,
and optionally (--rich) LightGBM + Vesta's engineered C*/D* columns.
Chronological split, isotonic calibration, F1 threshold chosen on the calibration split.
Does NOT touch the production model files.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, precision_recall_fscore_support, roc_auc_score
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


def evaluate(name: str, y_cal, p_cal_raw, y_te, p_te_raw) -> dict:
    iso = IsotonicRegression(out_of_bounds="clip").fit(p_cal_raw, y_cal)
    p_cal, p_te = iso.predict(p_cal_raw), iso.predict(p_te_raw)
    th = best_f1_threshold(y_cal, p_cal)
    pr, rc, f1, _ = precision_recall_fscore_support(y_te, p_te >= th, average="binary", zero_division=0)
    prev = float(np.mean(y_te))
    pr_auc = float(average_precision_score(y_te, p_te_raw))
    return {
        "model": name,
        "roc_auc": round(float(roc_auc_score(y_te, p_te_raw)), 4),
        "pr_auc": round(pr_auc, 4),
        "pr_auc_vs_prevalence": round(pr_auc / prev, 1),
        "brier_raw": round(float(brier_score_loss(y_te, np.clip(p_te_raw, 0, 1))), 5),
        "brier_calibrated": round(float(brier_score_loss(y_te, p_te)), 5),
        "ece_raw": round(ece(y_te, np.clip(p_te_raw, 0, 1)), 4),
        "ece_calibrated": round(ece(y_te, p_te), 4),
        "threshold": round(th, 4), "precision": round(float(pr), 4), "recall": round(float(rc), 4), "f1": round(float(f1), 4),
    }


def fit_lgbm(xtr, ytr, xes, yes) -> lgb.LGBMClassifier:
    spw = float((ytr == 0).sum() / max((ytr == 1).sum(), 1))
    m = lgb.LGBMClassifier(
        n_estimators=1500, learning_rate=0.05, num_leaves=63, min_child_samples=50, subsample=0.8, subsample_freq=1,
        colsample_bytree=0.8, reg_lambda=1.0, scale_pos_weight=spw, random_state=SEED, n_jobs=-1, verbose=-1,
    )
    m.fit(xtr, ytr, eval_set=[(xes, yes)], eval_metric="average_precision",
          callbacks=[lgb.early_stopping(100, verbose=False)])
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

    def lgbm_row(name: str, cols: list[str]) -> None:
        x = {k: design(d, cols) for k, d in (("core", core), ("es", es), ("cal", cal), ("te", te))}
        m = fit_lgbm(x["core"], y(core), x["es"], y(es))
        results.append({**evaluate(name, y(cal), m.predict_proba(x["cal"])[:, 1], y(te), m.predict_proba(x["te"])[:, 1]),
                        "best_iteration": int(m.best_iteration_ or 0)})

    lgbm_row("LightGBM (static)", static)
    lgbm_row("LightGBM + velocity features", with_vel)
    if rich and vesta:
        lgbm_row("LightGBM + velocity + Vesta C*/D* features", with_vel + vesta)

    return {
        "dataset": "IEEE-CIS Fraud Detection (train_transaction.csv)",
        "rows": n, "fraud_rate_overall": round(float(df["isFraud"].mean()), 5),
        "fraud_rate_test": round(float(te["isFraud"].mean()), 5),
        "split": "chronological 70/15/15 (train+early-stop / calibration / test)",
        "threshold_rule": "maximise F1 on the calibration split, applied unseen to test",
        "results": results,
    }


def to_markdown(r: dict) -> str:
    head = "| Model | ROC-AUC | PR-AUC (x prevalence) | Precision | Recall | ECE raw → calibrated |\n|---|---|---|---|---|---|\n"
    rows = "".join(
        f"| {m['model']} | {m['roc_auc']:.3f} | {m['pr_auc']:.3f} ({m['pr_auc_vs_prevalence']}x) | {m['precision']:.2f} | "
        f"{m['recall']:.2f} | {m['ece_raw']:.3f} → {m['ece_calibrated']:.4f} |\n" for m in r["results"])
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
    print("loading…")
    df = load(a.csv, a.nrows)
    print(f"{len(df):,} rows; computing velocity features…")
    df = add_velocity(df)
    print("training + evaluating…")
    r = run(df, a.rich)
    r["runtime_seconds"] = round(time.time() - t0, 1)

    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / "ieee_cis_metrics.json").write_text(json.dumps(r, indent=2))
    md = to_markdown(r)
    (OUT_DIR / "ieee_cis_results.md").write_text(md)
    print("\n" + md)
    print(f"saved to {OUT_DIR}")


if __name__ == "__main__":
    main()
