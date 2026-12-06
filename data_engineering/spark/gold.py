"""Gold layer builder: materializes analytical datasets from Silver."""
from __future__ import annotations

from dataclasses import dataclass

from pyspark.sql import SparkSession

from data_engineering.spark.aggregations import (
    compute_category_analytics,
    compute_daily_analytics,
    compute_fraud_score_distribution,
    compute_fraud_trends,
    compute_merchant_analytics,
    compute_monthly_analytics,
    compute_transaction_type_summary,
    compute_user_analytics,
)
from data_engineering.spark.incremental_processing import read_table
from data_engineering.spark.io_utils import write_spark_table
from data_engineering.storage.base import StorageBackend


@dataclass
class GoldResult:
    datasets: dict[str, str]
    row_counts: dict[str, int]


def build_gold_layer(
    spark: SparkSession,
    storage: StorageBackend,
    *,
    enable_delta: bool = False,
) -> GoldResult:
    """Recompute Gold analytical tables from the authoritative Silver dataset."""
    silver_uri = storage.resolve_uri("silver", "transactions")
    silver_df = read_table(spark, silver_uri, enable_delta=enable_delta).cache()

    builders = {
        "daily_analytics": compute_daily_analytics(silver_df),
        "monthly_analytics": compute_monthly_analytics(silver_df),
        "category_analytics": compute_category_analytics(silver_df),
        "merchant_analytics": compute_merchant_analytics(silver_df),
        "user_analytics": compute_user_analytics(silver_df),
        "fraud_analytics": compute_fraud_trends(silver_df),
        "fraud_score_distribution": compute_fraud_score_distribution(silver_df),
        "transaction_type_summary": compute_transaction_type_summary(silver_df),
    }

    datasets: dict[str, str] = {}
    row_counts: dict[str, int] = {}
    for name, df in builders.items():
        uri = storage.resolve_uri("gold", name)
        write_spark_table(df, uri, enable_delta=enable_delta, mode="overwrite")
        datasets[name] = uri
        row_counts[name] = df.count()

    silver_df.unpersist()
    return GoldResult(datasets=datasets, row_counts=row_counts)
