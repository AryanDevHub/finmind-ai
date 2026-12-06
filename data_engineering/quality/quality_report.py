"""Structured Data Quality Report schema and storage helper."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from data_engineering.storage.base import StorageBackend


class QualityReport(BaseModel):
    batch_id: str
    pipeline_status: Literal["COMPLETED", "FAILED"]
    generated_at: datetime
    processing_duration_seconds: float
    total_records: int
    valid_records: int
    rejected_records: int
    duplicate_records: int
    missing_value_counts: dict[str, int]
    rule_failure_counts: dict[str, int]
    quality_score: float
    quality_score_formula: str
    quarantine_uri: str | None = None


def save_quality_report(report: QualityReport, storage: StorageBackend) -> str:
    rel_path = f"metadata/quality_reports/{report.batch_id}.json"
    return storage.write_json(rel_path, report.model_dump(mode="json"))
