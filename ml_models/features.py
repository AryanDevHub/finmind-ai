"""features.py — Single shared point-in-time behavioral feature contract (Phase 6B).

Guarantees offline training and online serving agree identically on:
  - feature names, ordering, dtypes (`float32`), and missing/cold-start conventions
  - strictly causal windowing: ONLY prior transactions (t_prev < t_curr) are read
  - zero target or simulator-only attributes ever enter the feature matrix

Supports both:
  - `V1_FEATURES` (15 features): deployed model `a5c138cbc1af` contract
  - `V2_FEATURES` (25 features): expanded behavioral features (multi-window velocity,
    robust MAD z-score, category familiarity, inter-arrival time, cyclical hour, cold-start)
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Final, Sequence

import numpy as np
import pandas as pd

FEATURE_SCHEMA_V1: Final[str] = "v1.0"
FEATURE_SCHEMA_V2: Final[str] = "v2.0"

# Canonical 9 expense categories — single source of truth shared with scorer.py & trainer.
# Note: 'Salary' is income-only and excluded from expense fraud scoring.
EXPENSE_CATEGORIES: Final[tuple[str, ...]] = (
    "Food",
    "Transport",
    "Shopping",
    "Entertainment",
    "Bills",
    "Health",
    "Education",
    "Investment",
    "Other",
)
CATEGORY_FEATURES: Final[tuple[str, ...]] = tuple(f"cat_{c}" for c in EXPENSE_CATEGORIES)

V1_NUMERIC_FEATURES: Final[tuple[str, ...]] = (
    "amount",
    "hour",
    "day_of_week",
    "tx_count_5m",
    "tx_sum_24h",
    "amount_to_avg_ratio",
)
V1_FEATURES: Final[tuple[str, ...]] = (*V1_NUMERIC_FEATURES, *CATEGORY_FEATURES)

V2_NUMERIC_FEATURES: Final[tuple[str, ...]] = (
    "amount",
    "log_amount",
    "hour",
    "hour_sin",
    "hour_cos",
    "is_night_tx",
    "day_of_week",
    "tx_count_5m",
    "tx_count_1h",
    "tx_count_24h",
    "tx_sum_24h",
    "tx_sum_7d",
    "amount_to_avg_ratio",
    "amount_to_cat_median_ratio",
    "amount_mad_zscore",
    "category_familiarity",
    "log_seconds_since_prev",
    "user_tx_count_prior",
    "is_cold_start",
    "amount_std_prior",
)
V2_FEATURES: Final[tuple[str, ...]] = (*V2_NUMERIC_FEATURES, *CATEGORY_FEATURES)

_MIN_HISTORY_FOR_RATIO: Final[int] = 3
_HISTORY_CAP: Final[int] = 50
_WIN_5M: Final[float] = 300.0
_WIN_1H: Final[float] = 3_600.0
_WIN_24H: Final[float] = 86_400.0
_WIN_7D: Final[float] = 7 * 86_400.0
_DAY_SECS: Final[float] = 86_400.0
_SECONDS_CAP: Final[float] = 30 * 86_400.0


@dataclass(frozen=True, slots=True)
class PriorTxEvent:
    ts: float
    amount: float
    category: str


def _safe_category(category: str) -> str:
    return category if category in EXPENSE_CATEGORIES else "Other"


def _compute_single_row_from_prior(
    *,
    ts: float,
    amount: float,
    category: str,
    hour: int,
    day_of_week: int,
    prior: Sequence[PriorTxEvent],
) -> dict[str, float]:
    """Reference point-in-time feature builder for ONE transaction from strictly prior events.

    Events with `e.ts >= ts` are ignored defensively to guarantee zero future leakage.
    """
    amt = float(max(amount, 0.0))
    cat = _safe_category(category)

    # Strictly causal: prior events only, sorted chronologically
    causal = [e for e in prior if e.ts < ts]
    causal.sort(key=lambda e: e.ts)

    c5 = 0.0
    c1h = 0.0
    c24 = 0.0
    s24 = 0.0
    s7d = 0.0
    for e in causal:
        dt = ts - e.ts
        if dt <= _WIN_7D:
            s7d += e.amount
            if dt <= _WIN_24H:
                c24 += 1.0
                s24 += e.amount
                if dt <= _WIN_1H:
                    c1h += 1.0
                    if dt <= _WIN_5M:
                        c5 += 1.0

    hist_all = causal[-_HISTORY_CAP:]
    hist_amts = [e.amount for e in hist_all]
    n_prior = len(causal)
    cold = 1.0 if n_prior < _MIN_HISTORY_FOR_RATIO else 0.0

    if len(hist_amts) >= _MIN_HISTORY_FOR_RATIO:
        med = float(statistics.median(hist_amts))
        ratio = amt / med if med > 0.0 else 1.0
        abs_devs = [abs(x - med) for x in hist_amts]
        mad = float(statistics.median(abs_devs))
        # Consistent estimator of sigma under normality: 1.4826 * MAD
        denom = max(1.4826 * mad, 1.0)
        mad_z = float(np.clip((amt - med) / denom, -10.0, 20.0))
        std_prior = float(np.std(hist_amts))
    else:
        ratio = 1.0
        mad_z = 0.0
        std_prior = 0.0

    cat_amts = [e.amount for e in hist_all if _safe_category(e.category) == cat]
    if len(cat_amts) >= 2:
        cat_med = float(statistics.median(cat_amts))
        cat_ratio = amt / cat_med if cat_med > 0.0 else ratio
    else:
        cat_ratio = ratio

    cat_fam = (sum(1 for e in hist_all if _safe_category(e.category) == cat) / len(hist_all)) if hist_all else 0.0
    if causal:
        secs_prev = min(max(ts - causal[-1].ts, 0.0), _SECONDS_CAP)
    else:
        secs_prev = _SECONDS_CAP

    angle = 2.0 * math.pi * (hour % 24) / 24.0
    row: dict[str, float] = {
        "amount": amt,
        "log_amount": math.log1p(amt),
        "hour": float(hour),
        "hour_sin": math.sin(angle),
        "hour_cos": math.cos(angle),
        "is_night_tx": 1.0 if (hour < 6 or hour >= 23) else 0.0,
        "day_of_week": float(day_of_week),
        "tx_count_5m": c5,
        "tx_count_1h": c1h,
        "tx_count_24h": c24,
        "tx_sum_24h": round(s24, 4),
        "tx_sum_7d": round(s7d, 4),
        "amount_to_avg_ratio": ratio,
        "amount_to_cat_median_ratio": cat_ratio,
        "amount_mad_zscore": mad_z,
        "category_familiarity": cat_fam,
        "log_seconds_since_prev": math.log1p(secs_prev),
        "user_tx_count_prior": float(n_prior),
        "is_cold_start": cold,
        "amount_std_prior": std_prior,
    }
    for c in EXPENSE_CATEGORIES:
        row[f"cat_{c}"] = 1.0 if c == cat else 0.0
    return row


def compute_features_online(
    *,
    ts: float,
    amount: float,
    category: str,
    hour: int,
    day_of_week: int,
    prior: Sequence[PriorTxEvent],
    schema: str = FEATURE_SCHEMA_V2,
) -> np.ndarray:
    """Build (1, F) float32 vector for a single transaction from strictly prior events."""
    feats = _compute_single_row_from_prior(
        ts=ts, amount=amount, category=category, hour=hour, day_of_week=day_of_week, prior=prior
    )
    cols = V1_FEATURES if schema == FEATURE_SCHEMA_V1 else V2_FEATURES
    return np.asarray([[feats[c] for c in cols]], dtype=np.float32)


def compute_features_batch(df: pd.DataFrame) -> pd.DataFrame:
    """Vectorized/O(N log W) point-in-time batch builder matching `compute_features_online` exactly.

    Input columns required: `user_id`, `ts` (epoch seconds, UTC), `amount`, `category`.
    Never reads `is_fraud` or `incident_type`.
    Uses strictly causal prior window: `t_curr - window <= t_prev < t_curr`.
    """
    out = df.sort_values(["user_id", "ts"], kind="mergesort").reset_index(drop=True)
    n = len(out)
    ts_all = out["ts"].to_numpy(dtype=np.float64)
    amt_all = np.clip(out["amount"].to_numpy(dtype=np.float64), 0.0, None)
    cat_clean = out["category"].where(out["category"].isin(EXPENSE_CATEGORIES), "Other").to_numpy()
    cat_codes = np.array([EXPENSE_CATEGORIES.index(c) for c in cat_clean], dtype=np.int32)

    c5 = np.zeros(n, dtype=np.float64)
    c1h = np.zeros(n, dtype=np.float64)
    c24 = np.zeros(n, dtype=np.float64)
    s24 = np.zeros(n, dtype=np.float64)
    s7d = np.zeros(n, dtype=np.float64)
    ratio = np.ones(n, dtype=np.float64)
    cat_ratio = np.ones(n, dtype=np.float64)
    mad_z = np.zeros(n, dtype=np.float64)
    cat_fam = np.zeros(n, dtype=np.float64)
    log_gap = np.full(n, math.log1p(_SECONDS_CAP), dtype=np.float64)
    n_prior_arr = np.zeros(n, dtype=np.float64)
    cold_arr = np.ones(n, dtype=np.float64)
    std_arr = np.zeros(n, dtype=np.float64)

    for idx in out.groupby("user_id", sort=False).indices.values():
        t = ts_all[idx]
        a = amt_all[idx]
        cc = cat_codes[idx]
        m = len(t)
        pos = np.arange(m)
        prefix = np.concatenate([[0.0], np.cumsum(a)])

        # Strictly prior: index < j_end (where t[j] == t[i] is excluded!)
        j_end = np.searchsorted(t, t, side="left")
        j5 = np.searchsorted(t, t - _WIN_5M, side="left")
        j1h = np.searchsorted(t, t - _WIN_1H, side="left")
        j24 = np.searchsorted(t, t - _WIN_24H, side="left")
        j7d = np.searchsorted(t, t - _WIN_7D, side="left")

        c5[idx] = np.maximum(0, j_end - j5)
        c1h[idx] = np.maximum(0, j_end - j1h)
        c24[idx] = np.maximum(0, j_end - j24)
        s24[idx] = prefix[j_end] - prefix[j24]
        s7d[idx] = prefix[j_end] - prefix[j7d]
        n_prior_arr[idx] = j_end
        cold_arr[idx] = (j_end < _MIN_HISTORY_FOR_RATIO).astype(np.float64)

        # Inter-arrival time from strictly prior event
        for k in range(m):
            end_k = int(j_end[k])
            if end_k > 0:
                gap = min(max(t[k] - t[end_k - 1], 0.0), _SECONDS_CAP)
                log_gap[idx[k]] = math.log1p(gap)
                lo_k = max(0, end_k - _HISTORY_CAP)
                hist_a = a[lo_k:end_k]
                hist_c = cc[lo_k:end_k]
                # Category familiarity
                same_mask = hist_c == cc[k]
                same_cnt = int(same_mask.sum())
                cat_fam[idx[k]] = same_cnt / len(hist_a)
                if len(hist_a) >= _MIN_HISTORY_FOR_RATIO:
                    med = float(np.median(hist_a))
                    r_val = a[k] / med if med > 0.0 else 1.0
                    ratio[idx[k]] = r_val
                    mad = float(np.median(np.abs(hist_a - med)))
                    mad_z[idx[k]] = float(np.clip((a[k] - med) / max(1.4826 * mad, 1.0), -10.0, 20.0))
                    std_arr[idx[k]] = float(np.std(hist_a))
                    cat_ratio[idx[k]] = r_val
                if same_cnt >= 2:
                    cmed = float(np.median(hist_a[same_mask]))
                    cat_ratio[idx[k]] = a[k] / cmed if cmed > 0.0 else ratio[idx[k]]

    dt = pd.to_datetime(ts_all, unit="s", utc=True)
    hour = dt.hour.to_numpy(dtype=np.float64)
    angle = 2.0 * math.pi * (hour % 24.0) / 24.0

    out["log_amount"] = np.log1p(amt_all)
    out["hour"] = hour
    out["hour_sin"] = np.sin(angle)
    out["hour_cos"] = np.cos(angle)
    out["is_night_tx"] = ((hour < 6) | (hour >= 23)).astype(np.float64)
    out["day_of_week"] = dt.dayofweek.to_numpy(dtype=np.float64)
    out["tx_count_5m"] = c5
    out["tx_count_1h"] = c1h
    out["tx_count_24h"] = c24
    out["tx_sum_24h"] = np.round(s24, 4)
    out["tx_sum_7d"] = np.round(s7d, 4)
    out["amount_to_avg_ratio"] = ratio
    out["amount_to_cat_median_ratio"] = cat_ratio
    out["amount_mad_zscore"] = mad_z
    out["category_familiarity"] = cat_fam
    out["log_seconds_since_prev"] = log_gap
    out["user_tx_count_prior"] = n_prior_arr
    out["is_cold_start"] = cold_arr
    out["amount_std_prior"] = std_arr
    for i, c in enumerate(EXPENSE_CATEGORIES):
        out[f"cat_{c}"] = (cat_codes == i).astype(np.float32)
    return out


def validate_feature_schema(names: Sequence[str]) -> str:
    """Return matching schema version or raise ValueError on incompatible artifact."""
    t = tuple(names)
    if t == V1_FEATURES:
        return FEATURE_SCHEMA_V1
    if t == V2_FEATURES:
        return FEATURE_SCHEMA_V2
    raise ValueError(f"Incompatible feature schema ({len(t)} features): expected {FEATURE_SCHEMA_V1} ({len(V1_FEATURES)}) or {FEATURE_SCHEMA_V2} ({len(V2_FEATURES)})")
