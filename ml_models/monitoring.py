"""monitoring.py — Lightweight ML data-drift & score-shift monitoring (Phase 6E).

Pure NumPy/SciPy implementation (no heavy Evidently dependency required).
Strictly separates:
  - INPUT DATA DRIFT (PSI, KS statistic, missing rate, unknown category rate, cold-start share)
  - SCORE/ALERT SHIFT (score distribution PSI, alert rate delta)
  - MODEL PERFORMANCE (ONLY computed when trustworthy ground-truth labels are supplied!)
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Final

import numpy as np
from scipy.stats import ks_2samp

PSI_MINOR_THRESHOLD: Final[float] = 0.10
PSI_MAJOR_THRESHOLD: Final[float] = 0.25
DEFAULT_MIN_SAMPLES: Final[int] = 100


def compute_psi(reference: np.ndarray, current: np.ndarray, *, n_bins: int = 10) -> float:
    """Population Stability Index using reference quantile bins with epsilon smoothing."""
    ref = np.asarray(reference, dtype=np.float64)
    cur = np.asarray(current, dtype=np.float64)
    ref = ref[np.isfinite(ref)]
    cur = cur[np.isfinite(cur)]
    if len(ref) == 0 or len(cur) == 0:
        return 0.0
    edges = np.unique(np.quantile(ref, np.linspace(0.0, 1.0, n_bins + 1)))
    if len(edges) < 2:
        return 0.0
    edges[0] = -np.inf
    edges[-1] = np.inf
    ref_counts, _ = np.histogram(ref, bins=edges)
    cur_counts, _ = np.histogram(cur, bins=edges)
    eps = 1e-6
    ref_pct = np.clip(ref_counts / max(len(ref), 1), eps, 1.0)
    cur_pct = np.clip(cur_counts / max(len(cur), 1), eps, 1.0)
    return float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))


@dataclass(frozen=True, slots=True)
class FeatureDriftMetric:
    feature: str
    psi: float
    ks_stat: float
    ks_pvalue: float
    missing_rate_current: float
    status: str  # "stable" | "minor_shift" | "major_shift"


@dataclass(frozen=True, slots=True)
class DriftReport:
    generated_at: str
    reference_n: int
    current_n: int
    status: str  # "insufficient_data" | "stable" | "data_drift_detected" | "score_shift_detected"
    feature_drift: list[FeatureDriftMetric] = field(default_factory=list)
    score_psi: float | None = None
    alert_rate_reference: float | None = None
    alert_rate_current: float | None = None
    unknown_category_rate: float | None = None
    cold_start_rate: float | None = None
    delayed_feedback_count: int = 0
    labels_available: bool = False
    performance_note: str = (
        "Ground-truth fraud labels are not available for this window; precision/recall are NOT computed. "
        "Input distribution shift does NOT by itself prove concept drift or degraded fraud recall."
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate_drift(
    *,
    reference_features: dict[str, np.ndarray],
    current_features: dict[str, np.ndarray],
    reference_scores: np.ndarray | None = None,
    current_scores: np.ndarray | None = None,
    flag_threshold: float = 0.080357,
    unknown_category_rate: float | None = None,
    cold_start_rate: float | None = None,
    delayed_feedback_count: int = 0,
    min_samples: int = DEFAULT_MIN_SAMPLES,
) -> DriftReport:
    """Compare a current scoring window against a reference baseline honestly."""
    now = datetime.now(timezone.utc).isoformat()
    ref_n = min((len(v) for v in reference_features.values()), default=0)
    cur_n = min((len(v) for v in current_features.values()), default=0)

    if ref_n < min_samples or cur_n < min_samples:
        return DriftReport(
            generated_at=now,
            reference_n=ref_n,
            current_n=cur_n,
            status="insufficient_data",
            unknown_category_rate=unknown_category_rate,
            cold_start_rate=cold_start_rate,
            delayed_feedback_count=delayed_feedback_count,
            performance_note=f"Minimum {min_samples} samples required in both reference and current windows (got {ref_n} and {cur_n}).",
        )

    feat_metrics: list[FeatureDriftMetric] = []
    any_major = False
    for name, ref_arr in reference_features.items():
        if name not in current_features:
            continue
        cur_arr = np.asarray(current_features[name], dtype=np.float64)
        ref_clean = np.asarray(ref_arr, dtype=np.float64)
        missing_rate = float(np.mean(~np.isfinite(cur_arr))) if len(cur_arr) else 0.0
        ref_f = ref_clean[np.isfinite(ref_clean)]
        cur_f = cur_arr[np.isfinite(cur_arr)]
        psi = compute_psi(ref_f, cur_f)
        ks_res = ks_2samp(ref_f, cur_f) if (len(ref_f) > 0 and len(cur_f) > 0) else (0.0, 1.0)
        if psi >= PSI_MAJOR_THRESHOLD:
            st = "major_shift"
            any_major = True
        elif psi >= PSI_MINOR_THRESHOLD:
            st = "minor_shift"
        else:
            st = "stable"
        feat_metrics.append(FeatureDriftMetric(
            feature=name,
            psi=round(psi, 4),
            ks_stat=round(float(ks_res[0]), 4),
            ks_pvalue=round(float(ks_res[1]), 6),
            missing_rate_current=round(missing_rate, 4),
            status=st,
        ))

    score_psi: float | None = None
    ar_ref: float | None = None
    ar_cur: float | None = None
    score_shifted = False
    if reference_scores is not None and current_scores is not None and len(reference_scores) >= min_samples and len(current_scores) >= min_samples:
        rs = np.asarray(reference_scores, dtype=np.float64)
        cs = np.asarray(current_scores, dtype=np.float64)
        score_psi = round(compute_psi(rs, cs), 4)
        ar_ref = round(float(np.mean(rs >= flag_threshold)), 4)
        ar_cur = round(float(np.mean(cs >= flag_threshold)), 4)
        score_shifted = score_psi >= PSI_MAJOR_THRESHOLD

    overall = "data_drift_detected" if any_major else ("score_shift_detected" if score_shifted else "stable")
    return DriftReport(
        generated_at=now,
        reference_n=ref_n,
        current_n=cur_n,
        status=overall,
        feature_drift=feat_metrics,
        score_psi=score_psi,
        alert_rate_reference=ar_ref,
        alert_rate_current=ar_cur,
        unknown_category_rate=round(unknown_category_rate, 4) if unknown_category_rate is not None else None,
        cold_start_rate=round(cold_start_rate, 4) if cold_start_rate is not None else None,
        delayed_feedback_count=delayed_feedback_count,
        labels_available=False,
    )
