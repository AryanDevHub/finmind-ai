"""logging_util.py — Structured JSON logging, request-ID context, and PII/secret redaction."""
from __future__ import annotations

import json
import logging
import re
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

_SAFE_REQ_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

_REDACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Bearer / JWT tokens
    (re.compile(r"(?i)(authorization['\"]?\s*[:=]\s*['\"]?bearer\s+)[A-Za-z0-9._\-]+"), r"\1[REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"), "[JWT_REDACTED]"),
    # Secrets / cookies / passwords in key=value or JSON snippets
    (re.compile(r"(?i)((?:password|passwd|secret|api_key|api_secret|webhook_secret|refresh_token|access_token|set-cookie|cookie)['\"]?\s*[:=]\s*['\"]?)([^'\"\s,;}{]+)"), r"\1[REDACTED]"),
    # Postgres / Redis credentials in URLs
    (re.compile(r"((?:postgres(?:ql)?(?:\+asyncpg)?|rediss?)://[^:/@\s]+:)([^@\s]+)(@)"), r"\1[REDACTED]\3"),
    # Indian PII: PAN, Aadhaar, card numbers, long bank account numbers
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[PAN_REDACTED]"),
    (re.compile(r"\b[2-9]\d{3}[-\s]?\d{4}[-\s]?\d{4}\b"), "[AADHAAR_REDACTED]"),
    (re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"), "[CARD_REDACTED]"),
)


def sanitize_request_id(raw: str | None) -> str | None:
    if raw and _SAFE_REQ_ID_RE.fullmatch(raw.strip()):
        return raw.strip()
    return None


def redact_sensitive(text: str) -> str:
    """Scrub secrets, tokens, DB credentials, and high-risk Indian PII from log/error strings."""
    if not text:
        return text
    out = text
    for pattern, repl in _REDACT_PATTERNS:
        out = pattern.sub(repl, out)
    return out


class RedactingJsonFormatter(logging.Formatter):
    """Single-line JSON log formatter with request correlation ID and secret/PII scrubbing."""

    def format(self, record: logging.LogRecord) -> str:
        message = redact_sensitive(record.getMessage())
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get("-"),
            "msg": message,
        }
        for key in ("method", "path", "status", "latency_ms", "event", "actor_user_id", "outcome"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exc"] = redact_sensitive(self.formatException(record.exc_info))[:2000]
        return json.dumps(payload, default=str)


def configure_structured_logging(level: int = logging.INFO) -> None:
    """Idempotently attach RedactingJsonFormatter to the root logger."""
    root = logging.getLogger()
    if any(isinstance(h.formatter, RedactingJsonFormatter) for h in root.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingJsonFormatter())
    root.handlers = [handler]
    root.setLevel(level)
