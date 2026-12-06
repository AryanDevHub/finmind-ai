"""Silver layer processor: clean, deduplicate, validate, quarantine, and upsert."""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from data_engineering.quality.quality_engine import QualityEngine
from data_engineering.quality.quality_report import QualityReport, save_quality_report
from data_engineering.quality.quarantine import write_quarantine
from data_engineering.spark.cleaning import (
    deduplicate_transactions,
    handle_missing_values,
    normalize_categories,
    normalize_timestamps_to_utc,
    standardize_columns,
)
from data_engineering.spark.incremental_processing import upsert_silver_transactions
from data_engineering.storage.base import StorageBackend

SILVER_COLUMNS = [
    "transaction_id",
    "pseudonymous_user_id",
    "merchant",
    "amount",
    "currency",
    "category",
    "transaction_type",
    "occurred_at_utc",
    "created_at_utc",
    "occurred_date",
    "fraud_score",
    "risk_level",
    "is_flagged",
    "source",
    "batch_id",
    "ingestion_timestamp",
]


@dataclass
class SilverResult:
    silver_uri: str
    records_written: int
    quality_report: QualityReport
    report_path: str


def transform_to_silver_candidates(bronze_df: DataFrame) -> tuple[DataFrame, int]:
    """Run deterministic cleaning & deduplication on Bronze records."""
    cleaned = standardize_columns(bronze_df)
    cleaned = normalize_timestamps_to_utc(cleaned)
    cleaned = normalize_categories(cleaned)
    cleaned = handle_missing_values(cleaned)
    deduped_df, duplicates_df = deduplicate_transactions(cleaned)
    dup_count = duplicates_df.count()
    return deduped_df, dup_count


def process_silver(
    spark: SparkSession,
    bronze_df: DataFrame,
    storage: StorageBackend,
    batch_id: str,
    *,
    enable_delta: bool = False,
) -> SilverResult:
    """Execute Silver transformation, quality checks, quarantine, and idempotent upsert."""
    t0 = time.perf_counter()
    deduped_df, dup_count = transform_to_silver_candidates(bronze_df)

    engine = QualityEngine()
    qres = engine.validate(deduped_df, duplicate_count=dup_count)

    _, quarantine_uri = write_quarantine(
        qres.quarantined_df,
        storage,
        batch_id=batch_id,
        enable_delta=enable_delta,
    )

    silver_ready = qres.valid_df.select(*[F.col(c) for c in SILVER_COLUMNS])
    silver_uri = storage.resolve_uri("silver", "transactions")
    written = upsert_silver_transactions(
        spark,
        silver_ready,
        silver_uri,
        enable_delta=enable_delta,
    )
    duration = round(time.perf_counter() - t0, 3)

    report = QualityReport(
        batch_id=batch_id,
        pipeline_status="COMPLETED",
        generated_at=datetime.now(timezone.utc),
        processing_duration_seconds=duration,
        total_records=qres.total_records,
        valid_records=qres.valid_records,
        rejected_records=qres.rejected_records,
        duplicate_records=qres.duplicate_records,
        missing_value_counts=qres.missing_value_counts,
        rule_failure_counts=qres.rule_failure_counts,
        quality_score=qres.quality_score,
        quality_score_formula=qres.quality_score_formula,
        quarantine_uri=quarantine_uri,
    )
    report_path = save_quality_report(report, storage)
    return SilverResult(
        silver_uri=silver_uri,
        records_written=written,
        quality_report=report,
        report_path=report_path,
    )
