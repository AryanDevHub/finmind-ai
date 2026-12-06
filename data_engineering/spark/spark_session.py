"""SparkSession factory supporting local PySpark and optional Delta Lake."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from pyspark.sql import SparkSession

from data_engineering.config.settings import DEConfig, get_de_config


def _ensure_compatible_java() -> None:
    """On Windows with Java 24+ on PATH, prefer an installed JDK 17/21/22 if available."""
    if os.name != "nt":
        return
    candidates = [
        Path("C:/Program Files/Java/jdk-21"),
        Path("C:/Program Files/Java/jdk-17"),
        Path("C:/Program Files/Java/jdk-22"),
    ]
    for jdk in candidates:
        if (jdk / "bin" / "java.exe").exists():
            os.environ["JAVA_HOME"] = str(jdk)
            os.environ["PATH"] = f"{jdk / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}"
            return


def get_spark_session(config: DEConfig | None = None, *, app_name: str | None = None) -> SparkSession:
    """Create or retrieve a configured SparkSession (local or Delta-enabled)."""
    cfg = config or get_de_config()
    _ensure_compatible_java()

    # Ensure PySpark worker uses the exact same Python interpreter (critical on Windows venvs)
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")

    # On Windows, Hadoop's native winutils check can fail if HADOOP_HOME isn't set;
    # Spark's local filesystem works with a dummy directory or java.io.tmpdir if needed.
    if os.name == "nt" and not os.environ.get("HADOOP_HOME"):
        hadoop_tmp = Path(cfg.local_lake_root) / "_hadoop"
        (hadoop_tmp / "bin").mkdir(parents=True, exist_ok=True)
        os.environ["HADOOP_HOME"] = str(hadoop_tmp)

    java_opts = "-Djava.security.manager=allow"
    builder = (
        SparkSession.builder.appName(app_name or cfg.spark.app_name)
        .master(cfg.spark.master)
        .config("spark.sql.shuffle.partitions", str(cfg.spark.shuffle_partitions))
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.driver.memory", cfg.spark.driver_memory)
        .config("spark.driver.extraJavaOptions", java_opts)
        .config("spark.executor.extraJavaOptions", java_opts)
        .config("spark.ui.enabled", "false")
        .config("spark.sql.parquet.int96RebaseModeInWrite", "CORRECTED")
        .config("spark.sql.parquet.datetimeRebaseModeInWrite", "CORRECTED")
    )

    if cfg.spark.enable_delta:
        builder = (
            builder.config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
            .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        )
        try:
            from delta import configure_spark_with_delta_pip

            return configure_spark_with_delta_pip(builder).getOrCreate()
        except ImportError:
            pass

    return builder.getOrCreate()
