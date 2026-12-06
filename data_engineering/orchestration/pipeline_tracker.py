"""Persistent pipeline execution tracking (StorageBackend JSON + SQLite metadata table)."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from data_engineering.storage.base import StorageBackend

RunStatus = Literal["RUNNING", "COMPLETED", "FAILED"]

PIPELINE_RUNS_DDL = """
CREATE TABLE IF NOT EXISTS pipeline_runs (
    pipeline_run_id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    pipeline_name TEXT NOT NULL,
    execution_status TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT,
    records_extracted INTEGER NOT NULL DEFAULT 0,
    records_processed INTEGER NOT NULL DEFAULT 0,
    records_rejected INTEGER NOT NULL DEFAULT 0,
    records_written INTEGER NOT NULL DEFAULT 0,
    execution_duration REAL NOT NULL DEFAULT 0.0,
    error_message TEXT,
    execution_environment TEXT NOT NULL,
    source_watermark TEXT,
    target_watermark TEXT
);
"""


class PipelineRunRecord(BaseModel):
    pipeline_run_id: str
    batch_id: str
    pipeline_name: str = "FinMind_Transaction_ETL"
    execution_status: RunStatus
    start_time: datetime
    end_time: datetime | None = None
    records_extracted: int = 0
    records_processed: int = 0
    records_rejected: int = 0
    records_written: int = 0
    execution_duration: float = 0.0
    error_message: str | None = None
    execution_environment: str = "local"
    source_watermark: datetime | None = None
    target_watermark: datetime | None = None


class PipelineTracker:
    """Tracks pipeline run history in both storage JSON and local SQLite metadata."""

    def __init__(self, storage: StorageBackend, sqlite_path: str | Path | None = None) -> None:
        self.storage = storage
        self.sqlite_path = Path(sqlite_path) if sqlite_path else None
        if self.sqlite_path is not None:
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(self.sqlite_path) as conn:
                conn.executescript(PIPELINE_RUNS_DDL)

    def save_run(self, record: PipelineRunRecord) -> None:
        self.storage.write_json(f"metadata/pipeline_runs/{record.pipeline_run_id}.json", record.model_dump(mode="json"))
        if self.sqlite_path is not None:
            with sqlite3.connect(self.sqlite_path) as conn:
                conn.execute(
                    """
                    INSERT INTO pipeline_runs (
                        pipeline_run_id, batch_id, pipeline_name, execution_status,
                        start_time, end_time, records_extracted, records_processed,
                        records_rejected, records_written, execution_duration,
                        error_message, execution_environment, source_watermark, target_watermark
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(pipeline_run_id) DO UPDATE SET
                        execution_status = excluded.execution_status,
                        end_time = excluded.end_time,
                        records_extracted = excluded.records_extracted,
                        records_processed = excluded.records_processed,
                        records_rejected = excluded.records_rejected,
                        records_written = excluded.records_written,
                        execution_duration = excluded.execution_duration,
                        error_message = excluded.error_message,
                        target_watermark = excluded.target_watermark
                    """,
                    (
                        record.pipeline_run_id,
                        record.batch_id,
                        record.pipeline_name,
                        record.execution_status,
                        record.start_time.isoformat(),
                        record.end_time.isoformat() if record.end_time else None,
                        record.records_extracted,
                        record.records_processed,
                        record.records_rejected,
                        record.records_written,
                        record.execution_duration,
                        record.error_message,
                        record.execution_environment,
                        record.source_watermark.isoformat() if record.source_watermark else None,
                        record.target_watermark.isoformat() if record.target_watermark else None,
                    ),
                )
                conn.commit()

    def list_runs(self, limit: int = 50) -> list[PipelineRunRecord]:
        files = self.storage.list_files("metadata/pipeline_runs")
        runs = [PipelineRunRecord.model_validate(self.storage.read_json(f)) for f in files if f.endswith(".json")]
        return sorted(runs, key=lambda r: r.start_time, reverse=True)[:limit]
