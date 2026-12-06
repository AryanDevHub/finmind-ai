"""Incremental processing & idempotent MERGE/upsert utilities (Delta + Parquet fallback)."""
from __future__ import annotations

from pathlib import Path

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from data_engineering.spark.io_utils import read_spark_table, write_spark_table


def table_exists(uri: str, enable_delta: bool = False) -> bool:
    if uri.startswith("abfss://"):
        return True  # Caller checks via StorageBackend when on ADLS
    p = Path(uri)
    if not p.exists():
        return False
    if enable_delta:
        return (p / "_delta_log").exists()
    return any(p.rglob("*.parquet"))


def read_table(spark: SparkSession, uri: str, enable_delta: bool = False) -> DataFrame:
    return read_spark_table(spark, uri, enable_delta=enable_delta)


def upsert_silver_transactions(
    spark: SparkSession,
    new_silver_df: DataFrame,
    silver_uri: str,
    *,
    enable_delta: bool = False,
) -> int:
    """Idempotently merge new Silver records into `silver_uri` keyed by `transaction_id`."""
    count_new = new_silver_df.count()
    if count_new == 0:
        return 0

    if enable_delta:
        from delta.tables import DeltaTable

        if DeltaTable.isDeltaTable(spark, silver_uri):
            target = DeltaTable.forPath(spark, silver_uri)
            (
                target.alias("t")
                .merge(new_silver_df.alias("s"), "t.transaction_id = s.transaction_id")
                .whenMatchedUpdateAll()
                .whenNotMatchedInsertAll()
                .execute()
            )
            return count_new
        (
            new_silver_df.write.format("delta")
            .mode("overwrite")
            .partitionBy("occurred_date")
            .save(silver_uri)
        )
        return count_new

    # Portable Parquet fallback: union existing + new and deduplicate deterministically
    if table_exists(silver_uri, enable_delta=False):
        existing_df = read_spark_table(spark, silver_uri, enable_delta=False)
        combined = existing_df.unionByName(new_silver_df, allowMissingColumns=True)
        win = Window.partitionBy("transaction_id").orderBy(
            F.col("ingestion_timestamp").desc_nulls_last(),
            F.col("created_at_utc").desc_nulls_last(),
        )
        merged = combined.withColumn("_rn", F.row_number().over(win)).filter(F.col("_rn") == 1).drop("_rn")
        # Materialize before overwriting the same path on local filesystem
        merged_local = merged.localCheckpoint(eager=True)
        write_spark_table(
            merged_local,
            silver_uri,
            enable_delta=False,
            mode="overwrite",
            partition_by=["occurred_date"],
        )
    else:
        write_spark_table(
            new_silver_df,
            silver_uri,
            enable_delta=False,
            mode="overwrite",
            partition_by=["occurred_date"],
        )
    return count_new
