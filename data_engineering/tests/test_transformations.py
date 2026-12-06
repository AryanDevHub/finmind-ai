"""Tests for Bronze, Silver, and Gold Medallion transformations."""
from __future__ import annotations

from pyspark.sql import SparkSession

from data_engineering.config.settings import DEConfig
from data_engineering.orchestration.pipeline import FinMindETLPipeline
from data_engineering.spark.incremental_processing import read_table
from data_engineering.storage.local_storage import LocalStorage


def test_full_medallion_pipeline_produces_bronze_silver_gold(
    spark: SparkSession,
    local_cfg: DEConfig,
    local_storage: LocalStorage,
) -> None:
    pipeline = FinMindETLPipeline(config=local_cfg, storage=local_storage, spark=spark)
    res = pipeline.run(source="synthetic", num_records=500, seed=10)

    assert res.run_record.execution_status == "COMPLETED"
    assert res.quality_report.valid_records > 0
    assert res.quality_report.rejected_records > 0
    assert res.quality_report.duplicate_records > 0

    silver_df = read_table(spark, res.silver_uri)
    assert silver_df.count() == res.quality_report.valid_records

    for table_name in (
        "daily_analytics",
        "monthly_analytics",
        "category_analytics",
        "merchant_analytics",
        "user_analytics",
        "fraud_analytics",
        "fraud_score_distribution",
        "transaction_type_summary",
    ):
        assert res.gold_result.row_counts[table_name] > 0
