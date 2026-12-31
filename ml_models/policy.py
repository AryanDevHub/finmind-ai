"""policy.py — Versioned cost-sensitive risk decision policy (Phase 6C).

Strictly separates calibrated fraud probability estimation from operational
decisioning. FinMind AI is an ADVISORY risk-detection prototype — this policy
NEVER blocks real payments, transfers, or bank accounts automatically.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Final, Literal

import numpy as np

POLICY_VERSION: Final[str] = "risk-policy-v2.0"

RiskLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL", "UNSCORED"]
DecisionAction = Literal[
    "informational",
    "review_required",
    "high_risk_alert",
    "scoring_unavailable",
]


@dataclass(frozen=True, slots=True)
class RiskPolicy:
    policy_version: str = POLICY_VERSION
    medium_threshold: float = 0.040179
    high_threshold: float = 0.080357
    critical_threshold: float = 0.258065
    max_alerts_per_1k: float = 15.0
    review_cost_inr: float = 250.0
    fn_loss_fraction: float = 1.0
    auto_block_enabled: bool = False  # Non-negotiable safety invariant
    decision_support_only: bool = True

    def __post_init__(self) -> None:
        if not (0.0 <= self.medium_threshold <= self.high_threshold <= self.critical_threshold <= 1.0):
            raise ValueError("Policy thresholds must satisfy 0 <= medium <= high <= critical <= 1")
        if self.auto_block_enabled:
            raise ValueError("Automated real-money blocking is prohibited in FinMind AI")

    def decide(self, probability: float | None, *, scoring_available: bool = True) -> tuple[RiskLevel, DecisionAction, bool]:
        """Return (risk_level, action, is_flagged) from calibrated probability."""
        if not scoring_available or probability is None or np.isnan(probability):
            return "UNSCORED", "scoring_unavailable", False
        p = float(np.clip(probability, 0.0, 1.0))
        if p >= self.critical_threshold:
            return "CRITICAL", "high_risk_alert", True
        if p >= self.high_threshold:
            return "HIGH", "high_risk_alert", True
        if p >= self.medium_threshold:
            return "MEDIUM", "review_required", False
        return "LOW", "informational", False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def select_alert_budget_threshold(p: np.ndarray, *, max_alerts_per_1k: float) -> float:
    """Return the lowest threshold keeping expected alert volume <= max_alerts_per_1k."""
    if len(p) == 0:
        return 1.0
    frac = float(np.clip(max_alerts_per_1k / 1000.0, 1e-6, 1.0))
    return float(np.quantile(p, 1.0 - frac))


def evaluate_policy_tradeoff(
    y_true: np.ndarray,
    p_cal: np.ndarray,
    amounts: np.ndarray,
    *,
    thresholds: list[float] | None = None,
    review_cost_inr: float = 250.0,
    fn_loss_fraction: float = 1.0,
) -> list[dict[str, Any]]:
    """Produce a precision/recall/alert-rate/cost trade-off table across thresholds."""
    if thresholds is None:
        thresholds = [round(float(x), 4) for x in np.unique(np.quantile(p_cal, [0.90, 0.95, 0.98, 0.99, 0.995, 0.998]))]
    n = max(len(y_true), 1)
    rows: list[dict[str, Any]] = []
    for thr in thresholds:
        pred = p_cal >= thr
        tp = int((pred & (y_true == 1)).sum())
        fp = int((pred & (y_true == 0)).sum())
        fn = int((~pred & (y_true == 1)).sum())
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        cost = float((amounts * y_true * (~pred)).sum() * fn_loss_fraction + review_cost_inr * pred.sum())
        rows.append({
            "threshold": round(float(thr), 6),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "alerts_per_1k": round(float(pred.sum() / n * 1000.0), 2),
            "expected_cost_inr": round(cost, 2),
        })
    return rows


def recall_at_fpr(y_true: np.ndarray, scores: np.ndarray, target_fpr: float) -> float:
    """Recall achievable when false-positive rate <= target_fpr."""
    neg = scores[y_true == 0]
    pos = scores[y_true == 1]
    if len(neg) == 0 or len(pos) == 0:
        return 0.0
    thr = float(np.quantile(neg, 1.0 - target_fpr))
    return float((pos >= thr).mean())
