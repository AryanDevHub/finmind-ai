"""lineage.py — Lightweight OpenLineage-compatible JSON lineage emitter (Phase 7E).

Records run events (`START`, `COMPLETE`, `FAIL`) referencing source dataset, batch ID,
transformation version, output datasets, and quality summary — ZERO raw PII payloads.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

EventType = Literal["START", "COMPLETE", "FAIL"]


def build_lineage_event(
    *,
    event_type: EventType,
    run_id: str,
    job_name: str,
    batch_id: str,
    transformation_version: str,
    inputs: list[str],
    outputs: list[str],
    row_counts: dict[str, int] | None = None,
    quality_summary: dict[str, Any] | None = None,
    error_message: str | None = None,
) -> dict[str, Any]:
    """Build an OpenLineage v1-style JSON event without exposing sensitive financial rows."""
    return {
        "eventType": event_type,
        "eventTime": datetime.now(timezone.utc).isoformat(),
        "producer": "https://finmind.local/data-engineering/v2",
        "schemaURL": "https://openlineage.io/spec/1-0-5/OpenLineage.json#/definitions/RunEvent",
        "run": {
            "runId": run_id or str(uuid.uuid4()),
            "facets": {
                "finmindBatch": {
                    "batch_id": batch_id,
                    "transformation_version": transformation_version,
                    "row_counts": row_counts or {},
                    "quality_summary": quality_summary or {},
                    "error_message": error_message[:300] if error_message else None,
                }
            },
        },
        "job": {"namespace": "finmind-medallion", "name": job_name},
        "inputs": [{"namespace": "finmind-lake", "name": name} for name in inputs],
        "outputs": [{"namespace": "finmind-lake", "name": name} for name in outputs],
    }


def append_lineage_event(path: Path, event: dict[str, Any]) -> None:
    """Append one lineage JSONL record durably."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")
