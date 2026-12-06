"""Tests for incremental ETL, idempotent reruns, and late-arriving records."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from pyspark.sql import SparkSession

from data_engineering.config.settings import DEConfig
from data_engineering.orchestration.pipeline import FinMindETLPipeline
from data_engineering.spark.incremental_processing import read_table
from data_engineering.storage.local_storage import LocalStorage


def test_idempotent_rerun_does_not_duplicate_silver_or_warehouse(
    spark: SparkSession,
    local_cfg: DEConfig,
    local_storage: LocalStorage,
    tmp_path: Path,
) -> None:
    csv_path = tmp_path / "batch1.csv"
    df = pd.DataFrame([
        {"id": "tx-100", "pseudonymous_user_id": "usr_a", "merchant": "Swiggy", "amount": 300.0, "currency": "INR", "category": "Food", "transaction_type": "expense", "occurred_at": "2026-11-10T12:00:00Z", "created_at": "2026-11-10T12:00:00Z", "fraud_score": 10.0, "risk_level": "LOW", "is_flagged": False, "source": "bank_sync"},
        {"id": "tx-101", "pseudonymous_user_id": "usr_b", "merchant": "Uber", "amount": 450.0, "currency": "INR", "category": "Transport", "transaction_type": "expense", "occurred_at": "2026-11-10T13:00:00Z", "created_at": "2026-11-10T13:00:00Z", "fraud_score": 70.0, "risk_level": "HIGH", "is_flagged": True, "source": "bank_sync"},
    ])
    df.to_csv(csv_path, index=False)

    pipeline = FinMindETLPipeline(config=local_cfg, storage=local_storage, spark=spark)
    res1 = pipeline.run(source="csv", csv_path=csv_path)
    # Rerun the exact same Bronze batch idempotently
    res2 = pipeline.rerun_bronze_batch(res1.run_record.batch_id)

    silver_count = read_table(spark, res2.silver_uri).count()
    assert silver_count == 2
    assert res2.warehouse_result.total_fact_rows == 2


def test_late_arriving_record_and_incremental_watermark(
    spark: SparkSession,
    local_cfg: DEConfig,
    local_storage: LocalStorage,
    tmp_path: Path,
) -> None:
    pipeline = FinMindETLPipeline(config=local_cfg, storage=local_storage, spark=spark)
    t1 = datetime(2026, 11, 15, 10, 0, tzinfo=timezone.utc)
    res1 = pipeline.run(source="synthetic", num_records=200, seed=1, backfill_start=t1 - timedelta(days=5), backfill_end=t1)
    wm1 = pipeline.ingestion.watermarks.get_watermark("synthetic")
    assert wm1 is not None

    # Late-arriving record from an earlier date via CSV
    late_csv = tmp_path / "late.csv"
    pd.DataFrame([
        {"id": "tx-late-1", "pseudonymous_user_id": "usr_late", "merchant": "Zomato", "amount": 199.0, "currency": "INR", "category": "Food", "transaction_type": "expense", "occurred_at": "2026-11-01T08:30:00Z", "created_at": "2026-11-15T11:00:00Z", "fraud_score": 5.0, "risk_level": "LOW", "is_flagged": False, "source": "bank_sync"},
    ]).to_csv(late_csv, index=False)
    res2 = pipeline.run(source="csv", csv_path=late_csv, advance_watermark=False)

    assert res2.warehouse_result.total_fact_rows == res1.warehouse_result.total_fact_rows + 1
    assert pipeline.ingestion.watermarks.get_watermark("synthetic").last_batch_id == res1.run_record.batch_id
