"""scorer.py — hardened runtime fraud scoring for the FastAPI hot path (Phase 6D).

Loads the artifacts written by train_fraud_model.py and exposes a single
synchronous, allocation-light `score()` call:

    raw = ONNX Runtime (LightGBM, float32)
    p   = isotonic calibration (np.interp over stored knots)
    top-k attribution = LightGBM native TreeSHAP (`pred_contrib=True`)

Phase 6D hardening:
  - Uses canonical `V1_FEATURES` from `ml_models/features.py` (removes `cat_Salary` mismatch)
  - Validates feature schema and ONNX input shape on load
  - Verifies artifact SHA-256 checksums when present in `registry/manifest.json`
  - Uses versioned `RiskPolicy` (`UNSCORED` state supported honestly when unavailable)
  - Adds `explain_structured()` with TreeSHAP additivity check & plain-English summary
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

import lightgbm as lgb
import numpy as np
import onnxruntime as ort

from ml_models.features import EXPENSE_CATEGORIES, V1_FEATURES, validate_feature_schema
from ml_models.policy import RiskLevel, RiskPolicy
from ml_models.registry import sha256_file

_DEFAULT_DIR: Final[Path] = Path(__file__).resolve().parent
log = logging.getLogger("finmind.ml")

# Canonical 9-category fallback contract (fixes previous cat_Salary mismatch)
_FALLBACK_FEATURES: Final[list[str]] = list(V1_FEATURES)

_HUMAN_FEATURE_NAMES: Final[dict[str, str]] = {
    "amount": "transaction amount",
    "hour": "hour of day",
    "day_of_week": "day of week",
    "tx_count_5m": "recent 5-minute transaction burst",
    "tx_sum_24h": "24-hour cumulative spend",
    "amount_to_avg_ratio": "spend relative to personal median",
}


@dataclass(frozen=True, slots=True)
class RiskFactor:
    feature: str
    value: float
    contribution: float                      # TreeSHAP value, log-odds
    direction: Literal["increases_risk", "decreases_risk"]


@dataclass(frozen=True, slots=True)
class ScoreResult:
    probability: float                       # calibrated, in [0, 1]
    score_pct: float                         # probability * 100, 2 dp
    risk_level: RiskLevel
    is_flagged: bool
    factors: tuple[RiskFactor, ...]
    model_version: str
    policy_version: str = "risk-policy-v2.0"
    scoring_available: bool = True
    degraded_reason: str | None = None


class FraudScorer:
    """Thread-safe, load-once fraud scorer with schema/checksum validation."""

    def __init__(self, model_dir: Path | str | None = None, *, strict: bool = False) -> None:
        d = Path(model_dir) if model_dir else _DEFAULT_DIR
        self.degraded = False
        self.degraded_reason: str | None = None
        self.schema_version: str = "v1.0"
        self._sess = None
        self._booster = None
        self._in = ""
        self._prob_out = ""
        self.model_version: str = "fallback-heuristic"
        self.policy = RiskPolicy(medium_threshold=0.30, high_threshold=0.60, critical_threshold=0.85)
        self._cal_x = np.asarray([0.0, 1.0], dtype=np.float64)
        self._cal_y = np.asarray([0.0, 1.0], dtype=np.float64)
        self.feature_names: list[str] = list(_FALLBACK_FEATURES)

        try:
            loaded_features = json.loads((d / "feature_names.json").read_text(encoding="utf-8"))
            self.schema_version = validate_feature_schema(loaded_features)
            self.feature_names = list(loaded_features)

            metrics = json.loads((d / "model_metrics.json").read_text(encoding="utf-8"))
            self.model_version = metrics["model_version"]
            thr = metrics["thresholds"]
            self.policy = RiskPolicy(
                medium_threshold=float(thr["medium"]),
                high_threshold=float(thr["high"]),
                critical_threshold=float(thr["critical"]),
            )
            cal = json.loads((d / "calibrator.json").read_text(encoding="utf-8"))
            self._cal_x = np.asarray(cal["x"], dtype=np.float64)
            self._cal_y = np.asarray(cal["y"], dtype=np.float64)

            # Optional registry checksum verification if active manifest entry matches this model_version
            manifest_path = d / "registry" / "manifest.json"
            if manifest_path.is_file():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                entry = next((e for e in manifest.get("entries", []) if e.get("model_version") == self.model_version), None)
                if entry and entry.get("artifact_checksums"):
                    for fname, expected in entry["artifact_checksums"].items():
                        fp = d / fname
                        if not fp.is_file() or sha256_file(fp) != expected:
                            raise ValueError(f"Registry SHA-256 verification failed for {fname}")

            so = ort.SessionOptions()
            so.intra_op_num_threads = 1
            so.inter_op_num_threads = 1
            self._sess = ort.InferenceSession(
                str(d / "fraud_model.onnx"), so, providers=["CPUExecutionProvider"]
            )
            inp = self._sess.get_inputs()[0]
            self._in = inp.name
            expected_dim = len(self.feature_names)
            if len(inp.shape) == 2 and isinstance(inp.shape[1], int) and inp.shape[1] != expected_dim:
                raise ValueError(f"ONNX input dimension {inp.shape[1]} != feature schema length {expected_dim}")

            self._prob_out = self._sess.get_outputs()[1].name
            self._booster = lgb.Booster(model_file=str(d / "lgbm_booster.txt"))
            if self._booster.num_feature() != expected_dim:
                raise ValueError(f"LightGBM feature count {self._booster.num_feature()} != schema length {expected_dim}")
        except Exception as e:
            self._sess = None
            self._booster = None
            self.degraded = True
            self.degraded_reason = str(e)
            if strict:
                raise RuntimeError(
                    f"Fraud model artifacts missing, corrupt, or incompatible in {d} ({e}). "
                    "Run: python ml_models/train_fraud_model.py"
                ) from e
            log.error("Fraud model could not be loaded (%s): SERVING FALLBACK HEURISTIC", e)
            self.model_version = "fallback-heuristic"
            self.policy = RiskPolicy(medium_threshold=0.30, high_threshold=0.60, critical_threshold=0.85)
            self.feature_names = list(_FALLBACK_FEATURES)

        self._idx = {n: i for i, n in enumerate(self.feature_names)}
        self._categories = list(EXPENSE_CATEGORIES)

    # ── feature vector ─────────────────────────────────────────────────
    def build_vector(
        self, *, amount: float, category: str, hour: int, day_of_week: int,
        tx_count_5m: float, tx_sum_24h: float, amount_to_avg_ratio: float,
    ) -> np.ndarray:
        """Build the (1, F) float32 row. Unknown categories map to 'Other'."""
        x = np.zeros((1, len(self.feature_names)), dtype=np.float32)
        x[0, self._idx["amount"]] = amount
        x[0, self._idx["hour"]] = hour
        x[0, self._idx["day_of_week"]] = day_of_week
        x[0, self._idx["tx_count_5m"]] = tx_count_5m
        x[0, self._idx["tx_sum_24h"]] = tx_sum_24h
        x[0, self._idx["amount_to_avg_ratio"]] = amount_to_avg_ratio
        cat = category if category in self._categories else "Other"
        x[0, self._idx[f"cat_{cat}"]] = 1.0
        return x

    # ── scoring ────────────────────────────────────────────────────────
    def predict_raw_proba(self, x: np.ndarray) -> float:
        if self._sess is None:
            amt = float(x[0, self._idx.get("amount", 0)])
            return float(min(max(amt / 10000.0, 0.02), 0.95))
        raw = np.asarray(self._sess.run([self._prob_out], {self._in: x})[0])
        return float(raw[0, 1] if raw.ndim == 2 else raw[0])

    def predict_proba(self, x: np.ndarray) -> float:
        raw_p = self.predict_raw_proba(x)
        if self._sess is None:
            return raw_p
        return float(np.interp(raw_p, self._cal_x, self._cal_y))

    def explain(self, x: np.ndarray, top_k: int = 3) -> tuple[RiskFactor, ...]:
        if self._booster is None:
            amt = float(x[0, self._idx.get("amount", 0)])
            return (RiskFactor(feature="amount", value=amt, contribution=0.5, direction="increases_risk"),)
        contrib = self._booster.predict(x, pred_contrib=True, num_threads=1)[0][:-1]
        order = np.argsort(-np.abs(contrib))[:top_k]
        return tuple(
            RiskFactor(
                feature=self.feature_names[i],
                value=float(x[0, i]),
                contribution=round(float(contrib[i]), 4),
                direction="increases_risk" if contrib[i] > 0 else "decreases_risk",
            )
            for i in order
        )

    def explain_structured(self, x: np.ndarray, top_k: int = 3) -> dict[str, Any]:
        """Rich TreeSHAP attribution payload with additivity verification & honest caveats."""
        if self._booster is None:
            return {
                "available": False,
                "model_version": self.model_version,
                "space": "unavailable",
                "factors": [],
                "summary": "Model explanation is unavailable while serving in fallback mode.",
                "disclaimer": "Fallback heuristic does not provide TreeSHAP attribution.",
            }
        raw_margin = float(self._booster.predict(x, raw_score=True, num_threads=1)[0])
        full_contrib = self._booster.predict(x, pred_contrib=True, num_threads=1)[0]
        base_value = float(full_contrib[-1])
        contribs = full_contrib[:-1]
        sum_check_diff = abs((base_value + float(contribs.sum())) - raw_margin)
        order = np.argsort(-np.abs(contribs))[:top_k]
        factors = [
            {
                "feature": self.feature_names[i],
                "value": float(x[0, i]),
                "contribution": round(float(contribs[i]), 4),
                "direction": "increases_risk" if contribs[i] > 0 else "decreases_risk",
                "human_label": _HUMAN_FEATURE_NAMES.get(
                    self.feature_names[i],
                    f"category {self.feature_names[i].removeprefix('cat_')}" if self.feature_names[i].startswith("cat_") else self.feature_names[i],
                ),
            }
            for i in order
        ]
        top_up = [f["human_label"] for f in factors if f["direction"] == "increases_risk"]
        summary = (
            f"Top upward risk drivers in log-odds space: {', '.join(top_up)}."
            if top_up
            else "No top driver pushed the raw risk score upward."
        )
        return {
            "available": True,
            "model_version": self.model_version,
            "space": "uncalibrated_log_odds",
            "base_value": round(base_value, 4),
            "raw_margin": round(raw_margin, 4),
            "additivity_diff": float(sum_check_diff),
            "factors": factors,
            "summary": summary,
            "disclaimer": (
                "TreeSHAP values measure feature contributions in uncalibrated model log-odds. "
                "They are NOT probability percentages and do NOT prove fraud causation."
            ),
        }

    def score_unavailable(self, reason: str = "scoring_unavailable") -> ScoreResult:
        """Explicit UNSCORED result — never marks an unscored transaction as safe LOW."""
        return ScoreResult(
            probability=0.0,
            score_pct=0.0,
            risk_level="UNSCORED",
            is_flagged=False,
            factors=(),
            model_version=self.model_version,
            policy_version=self.policy.policy_version,
            scoring_available=False,
            degraded_reason=reason,
        )

    def score(self, *, explain: bool = True, top_k: int = 3, **features: float | int | str) -> ScoreResult:
        x = self.build_vector(**features)  # type: ignore[arg-type]
        p = self.predict_proba(x)
        level, _action, flagged = self.policy.decide(p, scoring_available=True)
        return ScoreResult(
            probability=p,
            score_pct=round(p * 100.0, 2),
            risk_level=level,
            is_flagged=flagged,
            factors=self.explain(x, top_k) if explain else (),
            model_version=self.model_version,
            policy_version=self.policy.policy_version,
            scoring_available=not self.degraded,
            degraded_reason=self.degraded_reason,
        )
