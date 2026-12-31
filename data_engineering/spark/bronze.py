"""Bronze layer ingestion: append-only raw preservation with lineage metadata."""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from data_engineering.spark.io_utils import write_spark_table
from data_engineering.spark.schema import RAW_TRANSACTION_SCHEMA
from data_engineering.storage.base import StorageBackend


def pandas_to_bronze_df(
    spark: SparkSession,
    pdf: pd.DataFrame,
    batch_id: str,
    source_system: str,
) -> DataFrame:
    """Convert an extracted pandas DataFrame into a lineage-tagged Bronze Spark DataFrame."""
    work = pdf.copy()
    for field in RAW_TRANSACTION_SCHEMA.fields:
        if field.name not in work.columns:
            work[field.name] = None
    work = work[[f.name for f in RAW_TRANSACTION_SCHEMA.fields]]

    # Coerce types safely for Spark Arrow/createDataFrame conversion (pandas 2.x & 3.x safe)
    for str_col in ("id", "pseudonymous_user_id", "merchant", "currency", "category", "transaction_type", "occurred_at", "created_at", "risk_level", "source"):
        work[str_col] = pd.Series(
            [None if pd.isna(v) else str(v) for v in work[str_col].tolist()],
            index=work.index,
            dtype=object,
        )
    for num_col in ("amount", "fraud_score"):
        work[num_col] = pd.to_numeric(work[num_col], errors="coerce")
    work["is_flagged"] = work["is_flagged"].map(lambda v: None if pd.isna(v) else bool(v))

    sdf = spark.createDataFrame(work, schema=RAW_TRANSACTION_SCHEMA)
    now_utc = datetime.now(timezone.utc)
    return (
        sdf.withColumn("batch_id", F.lit(batch_id))
        .withColumn("source_system", F.lit(source_system))
        .withColumn("ingestion_timestamp", F.lit(now_utc).cast("timestamp"))
        .withColumn("ingestion_date", F.lit(now_utc.strftime("%Y-%m-%d")))
    )


def write_bronze(
    spark: SparkSession,
    pdf: pd.DataFrame,
    storage: StorageBackend,
    batch_id: str,
    source_system: str,
    *,
    enable_delta: bool = False,
) -> tuple[DataFrame, str]:
    """Append raw records to Bronze storage partitioned by ingestion_date (never overwrites history)."""
    bronze_df = pandas_to_bronze_df(spark, pdf, batch_id=batch_id, source_system=source_system)
    bronze_uri = storage.resolve_uri("bronze", "transactions")
    write_spark_table(
        bronze_df,
        bronze_uri,
        enable_delta=enable_delta,
        mode="append",
        partition_by=["ingestion_date"],
    )
    return bronze_df, bronze_uri
