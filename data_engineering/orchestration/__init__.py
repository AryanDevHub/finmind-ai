"""Pipeline orchestration, execution tracking, and job runner.

Uses lazy imports so lightweight API/unit-test environments can import
pure-Python modules (e.g. `job_lifecycle`) without PySpark installed.
"""
from __future__ import annotations

from typing import Any

__all__ = [
    "FinMindETLPipeline",
    "PipelineExecutionResult",
    "PipelineRunRecord",
    "PipelineTracker",
]


def __getattr__(name: str) -> Any:
    if name in ("FinMindETLPipeline", "PipelineExecutionResult"):
        from data_engineering.orchestration import pipeline

        return getattr(pipeline, name)
    if name in ("PipelineRunRecord", "PipelineTracker"):
        from data_engineering.orchestration import pipeline_tracker

        return getattr(pipeline_tracker, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
