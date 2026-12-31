"""Incremental watermark and batch state tracking."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel

from data_engineering.storage.base import StorageBackend

BatchStatus = Literal["RUNNING", "COMPLETED", "FAILED"]


class WatermarkState(BaseModel):
    source_name: str
    last_occurred_at: datetime | None = None
    last_id: str | None = None
    last_batch_id: str | None = None
    updated_at: datetime

    def is_strictly_after(self, occurred_at: datetime, record_id: str) -> bool:
        """Compound watermark comparator handling identical timestamps without omission."""
        if self.last_occurred_at is None:
            return True
        if occurred_at > self.last_occurred_at:
            return True
        if occurred_at == self.last_occurred_at and (self.last_id is None or record_id > self.last_id):
            return True
        return False


class BatchRecord(BaseModel):
    batch_id: str
    source_name: str
    status: BatchStatus
    started_at: datetime
    completed_at: datetime | None = None
    records_extracted: int = 0
    watermark_from: datetime | None = None
    watermark_to: datetime | None = None
    last_id_to: str | None = None
    bronze_uri: str | None = None
    error_message: str | None = None


class WatermarkStore:
    """Persists incremental watermarks and batch metadata in the configured StorageBackend."""

    def __init__(self, storage: StorageBackend) -> None:
        self.storage = storage

    def _wm_path(self, source_name: str) -> str:
        return f"metadata/watermarks/{source_name}.json"

    def _batch_path(self, batch_id: str) -> str:
        return f"metadata/batches/{batch_id}.json"

    def get_watermark(self, source_name: str) -> WatermarkState | None:
        path = self._wm_path(source_name)
        if not self.storage.exists(path):
            return None
        return WatermarkState.model_validate(self.storage.read_json(path))

    def advance_watermark(
        self,
        source_name: str,
        last_occurred_at: datetime,
        last_id: str,
        batch_id: str,
    ) -> WatermarkState:
        """Advance watermark monotonically ONLY after durable downstream processing succeeds."""
        current = self.get_watermark(source_name)
        if current is not None and not current.is_strictly_after(last_occurred_at, last_id):
            # Never regress watermark during replay or historical backfill
            return current
        state = WatermarkState(
            source_name=source_name,
            last_occurred_at=last_occurred_at,
            last_id=last_id,
            last_batch_id=batch_id,
            updated_at=datetime.now(timezone.utc),
        )
        self.storage.write_json(self._wm_path(source_name), state.model_dump(mode="json"))
        return state

    def save_batch(self, record: BatchRecord) -> None:
        self.storage.write_json(self._batch_path(record.batch_id), record.model_dump(mode="json"))

    def get_batch(self, batch_id: str) -> BatchRecord | None:
        path = self._batch_path(batch_id)
        if not self.storage.exists(path):
            return None
        return BatchRecord.model_validate(self.storage.read_json(path))

    def list_batches(self, status: BatchStatus | None = None) -> list[BatchRecord]:
        files = self.storage.list_files("metadata/batches")
        records = [BatchRecord.model_validate(self.storage.read_json(f)) for f in files if f.endswith(".json")]
        if status is not None:
            records = [r for r in records if r.status == status]
        return sorted(records, key=lambda r: r.started_at, reverse=True)
