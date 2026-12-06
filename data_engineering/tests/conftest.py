"""Shared SparkSession and temporary LocalStorage fixtures for Data Engineering tests."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from pyspark.sql import SparkSession

from data_engineering.config.settings import DEConfig, SparkConfig, StorageConfig, WarehouseConfig
from data_engineering.spark.spark_session import _ensure_compatible_java
from data_engineering.storage.local_storage import LocalStorage


@pytest.fixture(scope="session")
def spark(tmp_path_factory: pytest.TempPathFactory) -> SparkSession:
    _ensure_compatible_java()
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    if os.name == "nt" and not os.environ.get("HADOOP_HOME"):
        hadoop_tmp = tmp_path_factory.mktemp("hadoop")
        (hadoop_tmp / "bin").mkdir(parents=True, exist_ok=True)
        os.environ["HADOOP_HOME"] = str(hadoop_tmp)

    java_opts = "-Djava.security.manager=allow"
    session = (
        SparkSession.builder.appName("FinMindDETests")
        .master("local[2]")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.driver.extraJavaOptions", java_opts)
        .config("spark.executor.extraJavaOptions", java_opts)
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    yield session
    session.stop()


@pytest.fixture()
def local_cfg(tmp_path: Path) -> DEConfig:
    return DEConfig(
        environment="local",
        storage=StorageConfig(backend="local", local_base_path=str(tmp_path), container="finmind-data"),
        spark=SparkConfig(enable_delta=False, shuffle_partitions=2),
        warehouse=WarehouseConfig(backend="sqlite", sqlite_path=str(tmp_path / "warehouse" / "dw.db")),
    )


@pytest.fixture()
def local_storage(local_cfg: DEConfig) -> LocalStorage:
    return LocalStorage(base_path=local_cfg.local_lake_root, container=local_cfg.storage.container)
