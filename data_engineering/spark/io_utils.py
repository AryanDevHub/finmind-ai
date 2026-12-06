"""Spark table I/O helpers supporting Delta, Parquet, and Windows local fallback without winutils.exe."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from pyspark.sql import DataFrame, SparkSession


def _has_winutils() -> bool:
    if os.name != "nt":
        return True
    hadoop_home = os.environ.get("HADOOP_HOME", "")
    return bool(hadoop_home and (Path(hadoop_home) / "bin" / "winutils.exe").exists())


def write_spark_table(
    df: DataFrame,
    uri: str,
    *,
    enable_delta: bool = False,
    mode: str = "append",
    partition_by: list[str] | None = None,
) -> None:
    """Write a Spark DataFrame to Delta or Parquet.

    On Windows without winutils.exe (local dev), writes standard Parquet via PyArrow
    after Spark finishes all distributed transformations so no Hadoop binary is required.
    """
    fmt = "delta" if enable_delta else "parquet"
    if _has_winutils() or uri.startswith("abfss://") or enable_delta:
        writer = df.write.format(fmt).mode(mode)
        if partition_by:
            writer = writer.partitionBy(*partition_by)
        writer.save(uri)
        return

    target = Path(uri)
    if mode == "overwrite" and target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)

    pdf = df.toPandas()
    if pdf.empty:
        return
    table = pa.Table.from_pandas(pdf, preserve_index=False)
    pq.write_to_dataset(
        table,
        root_path=str(target),
        partition_cols=partition_by or None,
    )


def read_spark_table(spark: SparkSession, uri: str, *, enable_delta: bool = False) -> DataFrame:
    fmt = "delta" if enable_delta else "parquet"
    if _has_winutils() or uri.startswith("abfss://") or enable_delta:
        return spark.read.format(fmt).load(uri)

    import numpy as np
    import pandas as pd

    dataset = pq.ParquetDataset(uri)
    pdf = dataset.read().to_pandas()
    # Normalize categorical partition columns and numpy array cells for Spark createDataFrame
    for col in pdf.columns:
        if isinstance(pdf[col].dtype, pd.CategoricalDtype):
            pdf[col] = pdf[col].astype(str)
        elif pdf[col].dtype == object and pdf[col].map(lambda v: isinstance(v, np.ndarray)).any():
            pdf[col] = pdf[col].map(lambda v: v.tolist() if isinstance(v, np.ndarray) else v)
    return spark.createDataFrame(pdf)
