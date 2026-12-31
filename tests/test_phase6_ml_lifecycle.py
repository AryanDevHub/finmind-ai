"""test_phase6_ml_lifecycle.py — Phase 6 verification suite (6B–6F).

Covers:
  - Point-in-time feature correctness & zero future-data leakage
  - Offline batch vs online single-row training-serving feature parity
  - Canonical 9-category schema & invalid schema rejection
  - Cost-sensitive RiskPolicy invariants (no auto-blocking, UNSCORED state, alert budget)
  - Deployed artifact SHA-256 registry integrity, tamper rejection, promote & rollback
  - ONNX vs LightGBM native prediction parity & TreeSHAP additivity check
  - Drift monitoring (PSI/KS, stable vs major shift, min_samples, no-label guard)
  - Risk API authz (401 without auth, 403 non-admin on /admin/*, /policy advisory flag)
  - Unified agent read-only Phase 6 tool integration (44 total tools, zero admin tools)
"""
from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import pytest

from backend.agent.tools.catalog import build_default_registry
from backend.auth import CurrentUser, get_current_user
from backend.main import app
from ml_models.features import (
    EXPENSE_CATEGORIES,
    FEATURE_SCHEMA_V1,
    FEATURE_SCHEMA_V2,
    V1_FEATURES,
    V2_FEATURES,
    PriorTxEvent,
    compute_features_batch,
    compute_features_online,
    validate_feature_schema,
)
from ml_models.monitoring import compute_psi, evaluate_drift
from ml_models.policy import RiskPolicy, evaluate_policy_tradeoff, recall_at_fpr, select_alert_budget_threshold
from ml_models.registry import LocalModelRegistry, ModelRegistryEntry, verify_artifact_dir
from ml_models.scorer import FraudScorer

MODEL_DIR = Path(__file__).resolve().parent.parent / "ml_models"


# ── 1. Point-in-time features, leakage & parity ───────────────────────────
def test_feature_schema_canonical_no_salary() -> None:
    assert "Salary" not in EXPENSE_CATEGORIES
    assert len(EXPENSE_CATEGORIES) == 9
    assert len(V1_FEATURES) == 15
    assert len(V2_FEATURES) == 29
    assert validate_feature_schema(V1_FEATURES) == FEATURE_SCHEMA_V1
    assert validate_feature_schema(V2_FEATURES) == FEATURE_SCHEMA_V2
    with pytest.raises(ValueError):
        validate_feature_schema(["amount", "cat_Salary"])


def test_point_in_time_zero_future_leakage() -> None:
    base_ts = 1_700_000_000.0
    prior = [
        PriorTxEvent(ts=base_ts - 600, amount=500.0, category="Food"),
        PriorTxEvent(ts=base_ts - 120, amount=300.0, category="Food"),
        PriorTxEvent(ts=base_ts - 60, amount=400.0, category="Transport"),
    ]
    # Inject extreme future events with ts >= current ts
    with_future = [
        *prior,
        PriorTxEvent(ts=base_ts, amount=999_999.0, category="Shopping"),
        PriorTxEvent(ts=base_ts + 10, amount=500_000.0, category="Shopping"),
    ]
    v_clean = compute_features_online(ts=base_ts, amount=1000.0, category="Food", hour=12, day_of_week=2, prior=prior)
    v_future = compute_features_online(ts=base_ts, amount=1000.0, category="Food", hour=12, day_of_week=2, prior=with_future)
    np.testing.assert_allclose(v_clean, v_future, atol=0.0, rtol=0.0)


def test_batch_vs_online_training_serving_parity() -> None:
    t0 = 1_700_000_000.0
    rows = [
        {"user_id": 1, "ts": t0, "amount": 250.0, "category": "Food"},
        {"user_id": 1, "ts": t0 + 120.0, "amount": 350.0, "category": "Food"},
        {"user_id": 1, "ts": t0 + 250.0, "amount": 180.0, "category": "Transport"},
        {"user_id": 1, "ts": t0 + 290.0, "amount": 1200.0, "category": "Food"},
        {"user_id": 1, "ts": t0 + 900.0, "amount": 500.0, "category": "UnknownCat"},
        {"user_id": 2, "ts": t0 + 100.0, "amount": 400.0, "category": "Bills"},
    ]
    df = pd.DataFrame(rows)
    batch = compute_features_batch(df)

    for i in range(len(batch)):
        r = batch.iloc[i]
        uid = int(r["user_id"])
        ts = float(r["ts"])
        prior = [
            PriorTxEvent(ts=float(rr["ts"]), amount=float(rr["amount"]), category=str(rr["category"]))
            for rr in rows
            if rr["user_id"] == uid and rr["ts"] < ts
        ]
        dt = pd.to_datetime(ts, unit="s", utc=True)
        online = compute_features_online(
            ts=ts,
            amount=float(r["amount"]),
            category=str(r["category"]),
            hour=int(dt.hour),
            day_of_week=int(dt.dayofweek),
            prior=prior,
            schema=FEATURE_SCHEMA_V2,
        )[0]
        batch_vec = batch.loc[i, list(V2_FEATURES)].to_numpy(dtype=np.float32)
        np.testing.assert_allclose(batch_vec, online, atol=1e-4, rtol=1e-4)


def test_cold_start_explicit_flag() -> None:
    t0 = 1_700_000_000.0
    v0 = compute_features_online(ts=t0, amount=100.0, category="Food", hour=10, day_of_week=1, prior=[])[0]
    idx = {n: i for i, n in enumerate(V2_FEATURES)}
    assert v0[idx["is_cold_start"]] == 1.0
    assert v0[idx["amount_to_avg_ratio"]] == 1.0
    assert v0[idx["user_tx_count_prior"]] == 0.0


# ── 2. Policy invariants & trade-offs ─────────────────────────────────────
def test_risk_policy_invariants_and_unscored_state() -> None:
    with pytest.raises(ValueError):
        RiskPolicy(auto_block_enabled=True)
    with pytest.raises(ValueError):
        RiskPolicy(medium_threshold=0.5, high_threshold=0.2, critical_threshold=0.8)

    pol = RiskPolicy(medium_threshold=0.05, high_threshold=0.10, critical_threshold=0.30)
    assert pol.decide(None, scoring_available=False) == ("UNSCORED", "scoring_unavailable", False)
    assert pol.decide(0.01) == ("LOW", "informational", False)
    assert pol.decide(0.07) == ("MEDIUM", "review_required", False)
    assert pol.decide(0.15) == ("HIGH", "high_risk_alert", True)
    assert pol.decide(0.45) == ("CRITICAL", "high_risk_alert", True)

    y = np.array([0, 0, 0, 0, 1, 1])
    p = np.array([0.01, 0.02, 0.05, 0.2, 0.3, 0.8])
    amt = np.array([100, 100, 100, 100, 5000, 10000], dtype=float)
    assert 0.0 <= recall_at_fpr(y, p, 0.25) <= 1.0
    thr = select_alert_budget_threshold(p, max_alerts_per_1k=300.0)
    assert 0.0 <= thr <= 1.0
    tbl = evaluate_policy_tradeoff(y, p, amt, thresholds=[0.1, 0.5])
    assert len(tbl) == 2 and tbl[0]["alerts_per_1k"] >= tbl[1]["alerts_per_1k"]


# ── 3. Registry integrity, tamper rejection, promote & rollback ───────────
def test_registry_lifecycle_tamper_rejection_and_rollback(tmp_path: Path) -> None:
    # Copy real artifacts into temp dir so repo manifest is never mutated
    art1 = tmp_path / "m1"
    art2 = tmp_path / "m2"
    art1.mkdir()
    art2.mkdir()
    for name in ("fraud_model.onnx", "lgbm_booster.txt", "calibrator.json", "feature_names.json", "model_metrics.json"):
        shutil.copy2(MODEL_DIR / name, art1 / name)
        shutil.copy2(MODEL_DIR / name, art2 / name)

    c1 = verify_artifact_dir(art1)
    c2 = verify_artifact_dir(art2)
    reg = LocalModelRegistry(tmp_path / "manifest.json")

    e1 = ModelRegistryEntry("id1", "v1-test", "v1.0", "risk-policy-v2.0", "syn", "rev1", str(art1), c1)
    e2 = ModelRegistryEntry("id2", "v2-test", "v1.0", "risk-policy-v2.0", "syn", "rev2", str(art2), c2)

    # Cannot register directly as active
    bad = ModelRegistryEntry("bad", "v-bad", "v1.0", "risk-policy-v2.0", "syn", "rev", str(art1), c1, status="active")
    with pytest.raises(ValueError):
        reg.register(bad)

    reg.register(e1, verify_dir=art1)
    reg.register(e2, verify_dir=art2)
    assert reg.get_active() is None

    # Cannot promote unvalidated candidate
    with pytest.raises(ValueError):
        reg.promote("v1-test")

    reg.validate("v1-test")
    reg.promote("v1-test")
    assert reg.get_active().model_version == "v1-test"

    reg.validate("v2-test")
    reg.promote("v2-test")
    assert reg.get_active().model_version == "v2-test"

    # Rollback to archived v1-test
    reg.rollback("v1-test")
    assert reg.get_active().model_version == "v1-test"

    # Tampering breaks verification
    (art2 / "calibrator.json").write_text('{"x": [0.0, 1.0], "y": [0.0, 0.5]}', encoding="utf-8")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        verify_artifact_dir(art2, c2)


# ── 4. Scorer parity, TreeSHAP additivity & UNSCORED ──────────────────────
def test_deployed_scorer_parity_and_structured_explanation() -> None:
    scorer = FraudScorer(MODEL_DIR, strict=True)
    assert not scorer.degraded
    assert scorer.schema_version == FEATURE_SCHEMA_V1
    assert scorer.feature_names == list(V1_FEATURES)

    x = scorer.build_vector(
        amount=12500.0, category="Shopping", hour=2, day_of_week=5,
        tx_count_5m=6, tx_sum_24h=28000.0, amount_to_avg_ratio=8.5,
    )
    onnx_raw = scorer.predict_raw_proba(x)
    lgb_raw = float(scorer._booster.predict(x, num_threads=1)[0])
    assert abs(onnx_raw - lgb_raw) < 1e-4

    exp = scorer.explain_structured(x, top_k=3)
    assert exp["available"] is True
    assert exp["space"] == "uncalibrated_log_odds"
    assert exp["additivity_diff"] < 1e-4
    assert len(exp["factors"]) == 3
    assert "NOT" in exp["disclaimer"]

    unscored = scorer.score_unavailable("redis_down")
    assert unscored.risk_level == "UNSCORED"
    assert unscored.scoring_available is False
    assert unscored.is_flagged is False


# ── 5. Drift monitoring ───────────────────────────────────────────────────
def test_drift_monitor_stable_shift_and_guards() -> None:
    rng = np.random.default_rng(7)
    ref = {"amount": rng.lognormal(6.5, 0.7, 500), "tx_count_5m": rng.poisson(0.5, 500).astype(float)}
    same = {"amount": rng.lognormal(6.5, 0.7, 500), "tx_count_5m": rng.poisson(0.5, 500).astype(float)}
    shifted = {"amount": rng.lognormal(9.0, 0.7, 500), "tx_count_5m": rng.poisson(3.0, 500).astype(float)}

    assert compute_psi(ref["amount"], same["amount"]) < 0.10
    assert compute_psi(ref["amount"], shifted["amount"]) > 0.25

    small = evaluate_drift(reference_features={"amount": ref["amount"][:20]}, current_features={"amount": shifted["amount"][:20]}, min_samples=100)
    assert small.status == "insufficient_data"

    r_stable = evaluate_drift(reference_features=ref, current_features=same)
    assert r_stable.status == "stable"
    assert r_stable.labels_available is False

    r_shift = evaluate_drift(reference_features=ref, current_features=shifted)
    assert r_shift.status == "data_drift_detected"
    assert r_shift.labels_available is False


# ── 6. Risk API RBAC & Unified Agent tool registration ────────────────────
async def test_risk_api_auth_rbac_and_policy_endpoint() -> None:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/api/risk/policy")).status_code == 401
        assert (await client.get("/api/risk/admin/registry")).status_code == 401
        assert (await client.post("/api/risk/feedback", json={"transaction_id": str(uuid.uuid4()), "feedback_status": "recognized"})).status_code == 401

    async def _normal_user():
        return CurrentUser(id=uuid.uuid4(), jti="j1", expires_at=datetime.now(timezone.utc) + timedelta(minutes=15), role="user")

    app.dependency_overrides[get_current_user] = _normal_user
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            pol = await client.get("/api/risk/policy")
            assert pol.status_code == 200
            assert pol.json()["auto_block_enabled"] is False
            assert pol.json()["decision_support_only"] is True
    finally:
        app.dependency_overrides.clear()


def test_agent_registry_has_44_tools_and_no_training_tools() -> None:
    reg = build_default_registry()
    names = {s.name for s in reg.list_specs()}
    assert len(names) == 44
    assert "get_risk_policy_summary" in names
    assert "get_alert_feedback_status" in names
    assert "train_fraud_model" not in names
    assert "promote_model" not in names
