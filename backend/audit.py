"""audit.py — Append-only audit logging helper for security & privileged operations."""
from __future__ import annotations

import logging
import uuid
from typing import Any, Literal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import AuditLog
from backend.logging_util import redact_sensitive, request_id_var

log = logging.getLogger("finmind.audit")
AuditOutcome = Literal["allowed", "denied", "succeeded", "failed"]


def _sanitize_meta(meta: dict[str, Any] | None) -> dict[str, Any] | None:
    if not meta:
        return None
    clean: dict[str, Any] = {}
    for k, v in meta.items():
        if any(s in k.lower() for s in ("password", "token", "secret", "cookie", "authorization", "key")):
            clean[k] = "[REDACTED]"
        elif isinstance(v, str):
            clean[k] = redact_sensitive(v)[:256]
        elif isinstance(v, (int, float, bool)) or v is None:
            clean[k] = v
        else:
            clean[k] = redact_sensitive(str(v))[:256]
    return clean


async def record_audit(
    session: AsyncSession,
    *,
    action: str,
    resource_type: str,
    outcome: AuditOutcome,
    actor_user_id: uuid.UUID | None = None,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    commit: bool = True,
) -> None:
    """Write an audit record safely. Never crashes the caller if the audit table is not yet migrated."""
    req_id = request_id_var.get("-")
    safe_meta = _sanitize_meta(metadata)
    log.info(
        "audit %s %s %s",
        action,
        resource_type,
        outcome,
        extra={
            "event": action,
            "actor_user_id": str(actor_user_id) if actor_user_id else None,
            "outcome": outcome,
        },
    )
    try:
        session.add(
            AuditLog(
                actor_user_id=actor_user_id,
                action=action[:64],
                resource_type=resource_type[:48],
                resource_id=str(resource_id)[:128] if resource_id is not None else None,
                outcome=outcome,
                request_id=None if req_id == "-" else req_id[:64],
                metadata_json=safe_meta,
            )
        )
        if commit:
            await session.commit()
    except SQLAlchemyError:
        if commit:
            await session.rollback()
        log.warning("Could not persist audit_logs entry for action=%s", action)
