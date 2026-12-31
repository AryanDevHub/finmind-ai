"""Reusable PySpark transformations, Medallion layers, and incremental MERGE utilities."""
from __future__ import annotations

from typing import Any

__all__ = ["get_spark_session"]


def __getattr__(name: str) -> Any:
    if name == "get_spark_session":
        from data_engineering.spark.spark_session import get_spark_session

        return get_spark_session
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
