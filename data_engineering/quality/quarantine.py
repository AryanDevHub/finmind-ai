"""Quarantine writer for invalid financial records."""
from __future__ import annotations

from datetime import datetime, timezone

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from data_engineering.spark.io_utils import write_spark_table
from data_engineering.storage.base import StorageBackend


def write_quarantine(
    quarantined_df: DataFrame,
    storage: StorageBackend,
    batch_id: str,
    *,
    enable_delta: bool = False,
) -> tuple[int, str | None]:
    """Persist rejected records with explicit rejection_reasons to silver/quarantined."""
    count = quarantined_df.count()
    if count == 0:
        return 0, None

    uri = storage.resolve_uri("silver", "quarantined")
    tagged = (
        quarantined_df.withColumn("batch_id", F.lit(batch_id))
        .withColumn("quarantined_at", F.lit(datetime.now(timezone.utc)).cast("timestamp"))
    )
    write_spark_table(
        tagged,
        uri,
        enable_delta=enable_delta,
        mode="append",
        partition_by=["batch_id"],
    )
    return count, uri
