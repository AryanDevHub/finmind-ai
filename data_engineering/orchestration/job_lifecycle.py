"""job_lifecycle.py — Explicit pipeline job state machine, idempotency & stale-job detection (Phase 7B).

Guarantees:
  - Strict allowed state transitions (cannot jump straight from QUEUED to SUCCEEDED).
  - Deterministic idempotency keys preventing duplicate dispatch of identical operations.
  - Stale-job detection via heartbeat timestamps for worker-crash recovery.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Final, Literal

JobState = Literal[
    "CREATED",
    "QUEUED",
    "RUNNING",
    "SUCCEEDED",
    "FAILED",
    "CANCELLATION_REQUESTED",
    "CANCELLED",
    "RETRY_SCHEDULED",
]

ALLOWED_TRANSITIONS: Final[dict[JobState, frozenset[JobState]]] = {
    "CREATED": frozenset({"QUEUED", "CANCELLED", "FAILED"}),
    "QUEUED": frozenset({"RUNNING", "CANCELLATION_REQUESTED", "CANCELLED", "FAILED"}),
    "RUNNING": frozenset({"SUCCEEDED", "FAILED", "CANCELLATION_REQUESTED", "RETRY_SCHEDULED"}),
    "CANCELLATION_REQUESTED": frozenset({"CANCELLED", "FAILED", "SUCCEEDED"}),
    "RETRY_SCHEDULED": frozenset({"QUEUED", "CANCELLED", "FAILED"}),
    "SUCCEEDED": frozenset(),
    "FAILED": frozenset({"RETRY_SCHEDULED"}),
    "CANCELLED": frozenset(),
}

TERMINAL_STATES: Final[frozenset[JobState]] = frozenset({"SUCCEEDED", "FAILED", "CANCELLED"})


def make_idempotency_key(*, pipeline_id: str, mode: str, source: str, scope: str) -> str:
    """Stable SHA-256 idempotency key for pipeline dispatch deduplication."""
    raw = f"{pipeline_id}|{mode}|{source}|{scope}".encode("utf-8")
    return "de_idem_" + hashlib.sha256(raw).hexdigest()[:24]


@dataclass
class PipelineJobRecord:
    run_id: str
    pipeline_id: str
    operation: str
    source_scope: str
    batch_id: str
    idempotency_key: str
    initiated_by: str
    state: JobState = "CREATED"
    current_stage: str = "init"
    stage_progress: dict[str, str] = field(default_factory=dict)
    row_counts: dict[str, int] = field(default_factory=dict)
    quality_summary: dict[str, Any] = field(default_factory=dict)
    error_category: str | None = None
    error_message: str | None = None
    retry_count: int = 0
    worker_id: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: datetime | None = None
    completed_at: datetime | None = None
    last_heartbeat_at: datetime | None = None
    config_version: str = "medallion-v2.0"

    def transition(
        self,
        new_state: JobState,
        *,
        stage: str | None = None,
        worker_id: str | None = None,
        error_category: str | None = None,
        error_message: str | None = None,
        now: datetime | None = None,
    ) -> None:
        ts = now or datetime.now(timezone.utc)
        if new_state not in ALLOWED_TRANSITIONS[self.state]:
            raise ValueError(f"Illegal pipeline transition: {self.state} -> {new_state}")
        self.state = new_state
        if stage is not None:
            self.current_stage = stage
            self.stage_progress[stage] = new_state
        if worker_id is not None:
            self.worker_id = worker_id
        if new_state == "RUNNING" and self.started_at is None:
            self.started_at = ts
        if new_state in TERMINAL_STATES:
            self.completed_at = ts
        if new_state == "RETRY_SCHEDULED":
            self.retry_count += 1
        if error_category is not None:
            self.error_category = error_category
        if error_message is not None:
            self.error_message = error_message[:500]
        self.last_heartbeat_at = ts

    def heartbeat(self, *, stage: str | None = None, now: datetime | None = None) -> None:
        self.last_heartbeat_at = now or datetime.now(timezone.utc)
        if stage is not None:
            self.current_stage = stage

    def is_stale(self, *, max_silence_seconds: int = 300, now: datetime | None = None) -> bool:
        if self.state != "RUNNING":
            return False
        ref = self.last_heartbeat_at or self.started_at or self.created_at
        ts = now or datetime.now(timezone.utc)
        return (ts - ref) > timedelta(seconds=max_silence_seconds)
