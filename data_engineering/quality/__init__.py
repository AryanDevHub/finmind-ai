"""Data Quality Framework: validation rules, quality engine, quarantine, and reporting.

Uses lazy imports so lightweight environments can import pure-Python
modules (e.g. `reconciliation`) without PySpark installed.
"""
from __future__ import annotations

from typing import Any

__all__ = [
    "QualityEngine",
    "QualityReport",
    "QualityValidationResult",
    "save_quality_report",
    "write_quarantine",
]


def __getattr__(name: str) -> Any:
    if name in ("QualityEngine", "QualityValidationResult"):
        from data_engineering.quality import quality_engine

        return getattr(quality_engine, name)
    if name in ("QualityReport", "save_quality_report"):
        from data_engineering.quality import quality_report

        return getattr(quality_report, name)
    if name == "write_quarantine":
        from data_engineering.quality import quarantine

        return getattr(quarantine, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
