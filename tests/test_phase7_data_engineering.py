"""test_phase7_data_engineering.py — Phase 7 verification suite (7B–7E).

Covers:
  - Celery dedicated `data_engineering` queue routing (lean worker isolated)
  - Pipeline job finite state machine, illegal transitions, idempotency keys & stale-job detection
  - Monotonic compound watermarks (identical timestamps, replay/backfill non-regression)
  - Data contracts & additive vs breaking schema evolution
  - Exact minor-unit (paise) row accounting & source-to-warehouse financial reconciliation
  - Idempotent SQLite Star Schema loader, additive `amount_paise` migration & BI query suite
  - OpenLineage-compatible JSON lineage emitter (zero raw PII payloads)
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from backend.celery_app import celery_app
from backend.de_router import _dispatch_de_task
from data_engineering.contracts import SILVER_CONTRACT_V1, SOURCE_CONTRACT_V1, evaluate_schema_evolution
from data_engineering.ingestion.watermark import WatermarkState, WatermarkStore
from data_engineering.lineage import append_lineage_event, build_lineage_event
from data_engineering.orchestration.job_lifecycle import (
    PipelineJobRecord,
    make_idempotency_key,
)
from data_engineering.quality.reconciliation import reconcile_batch, to_paise
from data_engineering.storage.local_storage import LocalStorage
from data_engineering.warehouse.loaders import WarehouseLoader


# ── 1. Worker routing isolation ───────────────────────────────────────────
def test_celery_routes_de_pipeline_to_dedicated_queue() -> None:
    routes = celery_app.conf.task_routes or {}
    assert routes["finmind.run_de_pipeline"]["queue"] == "data_engineering"
    assert celery_app.conf.task_default_queue == "celery"

    with patch.object(celery_app, "send_task") as mock_send:
        _dispatch_de_task({"pipeline_run_id": "r1", "batch_id": "b1", "mode": "run"})
        mock_send.assert_called_once()
        assert mock_send.call_args.kwargs.get("queue") == "data_engineering"


# ── 2. Job lifecycle FSM, idempotency & stale detection ───────────────────
def test_job_lifecycle_fsm_and_stale_detection() -> None:
    k1 = make_idempotency_key(pipeline_id="medallion", mode="run", source="postgres", scope="2026-12-31")
    k2 = make_idempotency_key(pipeline_id="medallion", mode="run", source="postgres", scope="2026-12-31")
    k3 = make_idempotency_key(pipeline_id="medallion", mode="backfill", source="postgres", scope="2026-12-31")
    assert k1 == k2 and k1 != k3

    t0 = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc)
    job = PipelineJobRecord(
        run_id="r1", pipeline_id="medallion", operation="run",
        source_scope="synthetic", batch_id="b1", idempotency_key=k1, initiated_by="admin1", created_at=t0,
    )
    # Illegal jump straight from CREATED -> SUCCEEDED
    with pytest.raises(ValueError, match="Illegal pipeline transition"):
        job.transition("SUCCEEDED", now=t0)

    job.transition("QUEUED", stage="dispatch", now=t0)
    job.transition("RUNNING", stage="bronze", worker_id="de_worker@h1", now=t0 + timedelta(seconds=5))
    assert not job.is_stale(max_silence_seconds=60, now=t0 + timedelta(seconds=30))
    assert job.is_stale(max_silence_seconds=60, now=t0 + timedelta(seconds=120))

    job.heartbeat(stage="silver", now=t0 + timedelta(seconds=125))
    assert not job.is_stale(max_silence_seconds=60, now=t0 + timedelta(seconds=130))

    job.transition("FAILED", stage="silver", error_category="quality_gate", error_message="boom", now=t0 + timedelta(seconds=140))
    job.transition("RETRY_SCHEDULED", stage="retry", now=t0 + timedelta(seconds=145))
    assert job.retry_count == 1
    job.transition("QUEUED", now=t0 + timedelta(seconds=150))
    job.transition("RUNNING", stage="bronze", now=t0 + timedelta(seconds=155))
    job.transition("SUCCEEDED", stage="warehouse_commit", now=t0 + timedelta(seconds=200))
    assert job.completed_at is not None


# ── 3. Compound monotonic watermarks ──────────────────────────────────────
def test_compound_watermark_handles_ties_and_blocks_regression(tmp_path: Path) -> None:
    store = WatermarkStore(LocalStorage(tmp_path))
    t1 = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 30, 12, 5, 0, tzinfo=timezone.utc)

    wm = store.advance_watermark("postgres_tx", t1, "tx_002", "b1")
    assert not wm.is_strictly_after(t1, "tx_001")
    assert not wm.is_strictly_after(t1, "tx_002")
    assert wm.is_strictly_after(t1, "tx_003")  # Same timestamp, higher ID -> INCLUDED!
    assert wm.is_strictly_after(t2, "tx_000")

    # Attempted regression (replay/backfill) must NOT move watermark backwards
    after_reg = store.advance_watermark("postgres_tx", t1, "tx_001", "b_old")
    assert after_reg.last_id == "tx_002"
    assert after_reg.last_batch_id == "b1"

    # Forward advance succeeds
    after_fwd = store.advance_watermark("postgres_tx", t1, "tx_003", "b2")
    assert after_fwd.last_id == "tx_003"
    assert after_fwd.last_batch_id == "b2"


# ── 4. Data contracts & schema evolution ──────────────────────────────────
def test_data_contracts_and_schema_evolution() -> None:
    cols = [c.name for c in SOURCE_CONTRACT_V1.columns]
    res_same = evaluate_schema_evolution(SOURCE_CONTRACT_V1, cols)
    assert res_same["compatibility"] == "compatible_identical"

    res_add = evaluate_schema_evolution(SOURCE_CONTRACT_V1, [*cols, "upi_reference_id"])
    assert res_add["compatibility"] == "compatible_additive"
    assert res_add["added_columns"] == ["upi_reference_id"]
    assert res_add["action"] == "preserve_and_warn"

    res_break = evaluate_schema_evolution(SILVER_CONTRACT_V1, [c for c in cols if c != "amount"])
    assert res_break["compatibility"] == "breaking_incompatible"
    assert "amount" in res_break["missing_required"]
    assert res_break["action"] == "reject"


# ── 5. Exact paise reconciliation & Star Schema BI queries ────────────────
def test_exact_paise_reconciliation_and_warehouse_idempotency(tmp_path: Path) -> None:
    assert to_paise(Decimal("0.10")) + to_paise(Decimal("0.20")) == to_paise(Decimal("0.30")) == 30
    assert to_paise("1234.56") == 123456
    with pytest.raises(ValueError):
        to_paise(None)
    with pytest.raises(ValueError):
        to_paise("not-money")

    db_path = tmp_path / "dw.db"
    # Simulate legacy DB without amount_paise column to verify additive migration
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE dim_user (user_key INTEGER PRIMARY KEY AUTOINCREMENT, pseudonymous_user_id TEXT NOT NULL UNIQUE, user_segment TEXT NOT NULL DEFAULT 'standard', first_seen_date TEXT NOT NULL)")
        conn.execute("CREATE TABLE dim_date (date_key INTEGER PRIMARY KEY, full_date TEXT NOT NULL UNIQUE, day INTEGER NOT NULL, month INTEGER NOT NULL, quarter INTEGER NOT NULL, year INTEGER NOT NULL, weekday TEXT NOT NULL)")
        conn.execute("CREATE TABLE dim_category (category_key INTEGER PRIMARY KEY AUTOINCREMENT, category_name TEXT NOT NULL UNIQUE)")
        conn.execute("CREATE TABLE dim_merchant (merchant_key INTEGER PRIMARY KEY AUTOINCREMENT, merchant_name TEXT NOT NULL UNIQUE, merchant_category TEXT)")
        conn.execute("CREATE TABLE fact_transactions (transaction_key INTEGER PRIMARY KEY AUTOINCREMENT, source_transaction_id TEXT NOT NULL UNIQUE, user_key INTEGER NOT NULL, date_key INTEGER NOT NULL, category_key INTEGER NOT NULL, merchant_key INTEGER NOT NULL, transaction_amount REAL NOT NULL, transaction_type TEXT NOT NULL, currency TEXT NOT NULL DEFAULT 'INR', fraud_score REAL NOT NULL, risk_level TEXT NOT NULL, is_flagged INTEGER NOT NULL, source_system TEXT NOT NULL, batch_id TEXT NOT NULL, occurred_at_utc TEXT NOT NULL)")

    df = pd.DataFrame([
        {"transaction_id": "t1", "pseudonymous_user_id": "u1", "amount": 100.10, "amount_paise": 10010, "currency": "INR", "transaction_type": "expense", "category": "Food", "merchant": "Swiggy", "occurred_at_utc": "2026-12-01T10:00:00Z", "fraud_score": 2.0, "risk_level": "LOW", "is_flagged": False, "source": "synthetic", "batch_id": "b1"},
        {"transaction_id": "t2", "pseudonymous_user_id": "u1", "amount": 200.20, "amount_paise": 20020, "currency": "INR", "transaction_type": "expense", "category": "Shopping", "merchant": "Amazon", "occurred_at_utc": "2026-12-02T11:00:00Z", "fraud_score": 18.5, "risk_level": "HIGH", "is_flagged": True, "source": "synthetic", "batch_id": "b1"},
        {"transaction_id": "t3", "pseudonymous_user_id": "u2", "amount": 50000.00, "amount_paise": 5000000, "currency": "INR", "transaction_type": "income", "category": "Salary", "merchant": "Acme", "occurred_at_utc": "2026-12-01T09:00:00Z", "fraud_score": 0.0, "risk_level": "LOW", "is_flagged": False, "source": "synthetic", "batch_id": "b1"},
    ])
    loader = WarehouseLoader(db_path)
    res1 = loader.load_from_pandas(df)
    res2 = loader.load_from_pandas(df)  # Idempotent rerun
    assert res1.total_fact_rows == 3
    assert res2.total_fact_rows == 3
    assert loader.total_amount_paise(batch_id="b1") == 5030030

    rec_ok = reconcile_batch(
        batch_id="b1", source_rows=5, accepted_rows=3, duplicate_rows=1, quarantined_rows=1,
        source_accepted_paise=5030030, warehouse_loaded_paise=loader.total_amount_paise(batch_id="b1"),
    )
    assert rec_ok.passed is True
    assert rec_ok.quality_rate_pct == 75.0  # 3 / (5 - 1) = 75%, invalid row NOT hidden!

    rec_bad = reconcile_batch(
        batch_id="b1", source_rows=5, accepted_rows=3, duplicate_rows=1, quarantined_rows=1,
        source_accepted_paise=5030030, warehouse_loaded_paise=5030029,
    )
    assert rec_bad.passed is False
    assert rec_bad.paise_difference == -1

    # Verify every curated Phase 7 BI query executes cleanly!
    sql_text = (Path(__file__).resolve().parent.parent / "data_engineering" / "warehouse" / "queries" / "phase7_bi_queries.sql").read_text(encoding="utf-8")
    stmts = [s.strip() for s in sql_text.split(";") if s.strip() and not s.strip().startswith("--") or ("SELECT" in s or "WITH" in s)]
    for stmt in stmts:
        rows = loader.query(stmt)
        assert len(rows) >= 1


# ── 6. OpenLineage-compatible lineage emitter ─────────────────────────────
def test_lineage_event_schema_and_no_pii(tmp_path: Path) -> None:
    ev = build_lineage_event(
        event_type="COMPLETE",
        run_id="run_1",
        job_name="finmind_medallion_etl",
        batch_id="b1",
        transformation_version="medallion-v2.0",
        inputs=["bronze/transactions/batch=b1"],
        outputs=["silver/transactions/batch=b1", "dw.fact_transactions"],
        row_counts={"source": 100, "accepted": 98, "quarantined": 2},
    )
    out_file = tmp_path / "lineage.jsonl"
    append_lineage_event(out_file, ev)
    loaded = json.loads(out_file.read_text(encoding="utf-8").strip())
    assert loaded["eventType"] == "COMPLETE"
    assert loaded["job"]["name"] == "finmind_medallion_etl"
    assert "pan" not in json.dumps(loaded).lower()
    assert "description" not in json.dumps(loaded).lower()
