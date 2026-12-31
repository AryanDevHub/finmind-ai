"""memory.py — Tenant-scoped conversation state & context store.

Distinguishes user statements, verified facts, and prior model explanations.
Previous assistant messages are NEVER treated as verified financial evidence.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class ConversationMessage:
    id: str
    role: str  # "user" | "assistant" | "system"
    content: str
    run_id: str | None = None
    origin: str = "user_statement"  # "user_statement" | "model_explanation" | "verified_tool"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class ConversationRecord:
    id: str
    user_id: str
    title: str
    active_financial_year: str | None = None
    active_document_ids: list[str] = field(default_factory=list)
    last_tool_summary: str | None = None
    messages: list[ConversationMessage] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class InMemoryConversationStore:
    """Tenant-isolated in-memory store for dev/eval & gated-DB mode (never shares across users)."""

    def __init__(self, max_messages_per_conv: int = 40) -> None:
        self._convs: dict[str, ConversationRecord] = {}
        self._max_msgs = max_messages_per_conv

    def create(self, user_id: uuid.UUID, title: str = "New Financial Analysis", *, active_fy: str | None = None) -> ConversationRecord:
        cid = str(uuid.uuid4())
        rec = ConversationRecord(id=cid, user_id=str(user_id), title=title[:120], active_financial_year=active_fy)
        self._convs[cid] = rec
        return rec

    def get(self, user_id: uuid.UUID, conv_id: str) -> ConversationRecord | None:
        rec = self._convs.get(conv_id)
        if rec is None or rec.user_id != str(user_id):
            return None
        return rec

    def list_for_user(self, user_id: uuid.UUID) -> list[ConversationRecord]:
        return sorted(
            [r for r in self._convs.values() if r.user_id == str(user_id)],
            key=lambda r: r.updated_at,
            reverse=True,
        )

    def rename(self, user_id: uuid.UUID, conv_id: str, new_title: str) -> ConversationRecord | None:
        rec = self.get(user_id, conv_id)
        if rec is None:
            return None
        rec.title = new_title.strip()[:120] or rec.title
        rec.updated_at = datetime.now(timezone.utc).isoformat()
        return rec

    def delete(self, user_id: uuid.UUID, conv_id: str) -> bool:
        rec = self.get(user_id, conv_id)
        if rec is None:
            return False
        del self._convs[conv_id]
        return True

    def append_message(
        self,
        user_id: uuid.UUID,
        conv_id: str,
        *,
        role: str,
        content: str,
        origin: str,
        run_id: str | None = None,
        active_fy: str | None = None,
        last_tool_summary: str | None = None,
    ) -> ConversationMessage | None:
        rec = self.get(user_id, conv_id)
        if rec is None:
            return None
        msg = ConversationMessage(
            id=f"msg_{uuid.uuid4().hex[:12]}",
            role=role,
            content=content[:6000],
            origin=origin,
            run_id=run_id,
        )
        rec.messages.append(msg)
        if len(rec.messages) > self._max_msgs:
            rec.messages = rec.messages[-self._max_msgs :]
        if active_fy:
            rec.active_financial_year = active_fy
        if last_tool_summary:
            rec.last_tool_summary = last_tool_summary[:300]
        rec.updated_at = datetime.now(timezone.utc).isoformat()
        return msg

    def context_history(self, user_id: uuid.UUID, conv_id: str, limit: int = 8) -> list[dict[str, str]]:
        rec = self.get(user_id, conv_id)
        if rec is None:
            return []
        return [
            {"role": m.role, "content": m.content}
            for m in rec.messages[-limit:]
            if m.role in ("user", "assistant")
        ]

    def summary_dict(self, rec: ConversationRecord) -> dict[str, Any]:
        return {
            "id": rec.id,
            "title": rec.title,
            "active_financial_year": rec.active_financial_year,
            "active_document_ids": list(rec.active_document_ids),
            "message_count": len(rec.messages),
            "last_tool_summary": rec.last_tool_summary,
            "created_at": rec.created_at,
            "updated_at": rec.updated_at,
        }


DEFAULT_CONVERSATION_STORE = InMemoryConversationStore()
