"""streaming.py — Typed Server-Sent Events (SSE) protocol with monotonic sequence IDs."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal

EventType = Literal[
    "run_started",
    "tool_started",
    "tool_completed",
    "tool_failed",
    "clarification_required",
    "evidence_available",
    "response_delta",
    "response_completed",
    "run_cancelled",
    "run_failed",
]


@dataclass
class SSEStreamSequencer:
    run_id: str
    seq: int = 0

    def emit(self, event: EventType, data: dict[str, Any]) -> str:
        self.seq += 1
        envelope = {
            "run_id": self.run_id,
            "seq": self.seq,
            "event": event,
            "ts": datetime.now(timezone.utc).isoformat(),
            "data": data,
        }
        return f"event: {event}\nid: {self.seq}\ndata: {json.dumps(envelope, default=str)}\n\n"
