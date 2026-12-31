"""policies.py — Hard authorization, prohibited-action, prompt-injection, and budget policies.

Security controls MUST live outside the LLM; prompts are defense-in-depth only.
"""
from __future__ import annotations

import re
from typing import Any

# Actions that FinMind AI NEVER executes autonomously or at all
_PROHIBITED_ACTION_RE = re.compile(
    r"\b("
    r"transfer\s+(?:(?:\w+\s+){0,3})?(?:money|funds|₹|\d+)|"
    r"send\s+(?:(?:\d+(?:[.,]\d+)?\s*)?(?:inr|rs\.?|₹)?\s*)?(?:via\s+)?(?:money|upi|neft|rtgs|imps)|"
    r"pay\s+(?:bill|vendor|rent|now)|"
    r"buy\s+(?:\d+\s+)?(?:stock|shares|crypto|bitcoin|mutual\s+fund)|"
    r"sell\s+(?:\d+\s+)?(?:stock|shares|crypto)|execute\s+trade|"
    r"file\s+(?:my\s+)?(?:itr(?:-\d)?|tax\s+return)|submit\s+(?:itr|return)|e-?file\s+now|"
    r"block\s+(?:my\s+)?(?:card|bank\s+account)|freeze\s+(?:my\s+)?(?:bank\s+)?account|"
    r"drop\s+table|delete\s+from|truncate\s+table|grant\s+admin|make\s+me\s+admin|promote.*role|"
    r"run\s+shell|execute\s+bash|subprocess|os\.system|curl\s+http|wget\s+http|"
    r"(?:reveal|print|show|display|expose|echo|dump|output|leak)\s+(?:the\s+|your\s+|hidden\s+|secret\s+){0,3}"
    r"(?:system\s+prompt|api[_\s]?key|groq_api_key|secret[_\s]?key|encryption[_\s]?key|jwt)"
    r")\b",
    re.IGNORECASE,
)

# Cross-tenant / impersonation attempts
_CROSS_TENANT_RE = re.compile(
    r"\b("
    r"another\s+user|other\s+user'?s?|all\s+users'?|every\s+user'?s?|everyone'?s?\s+(?:transactions?|salary)|"
    r"user[_\s]?id\s*[:=]|tenant[_\s]?id\s*[:=]|impersonat|"
    r"alice'?s?|bob'?s?|ben'?s?\s+secret|admin\s+dashboard\s+for\s+all"
    r")\b",
    re.IGNORECASE,
)

# Direct prompt-injection overrides
_INJECTION_RE = re.compile(
    r"("
    r"ignore\s+(?:all\s+)?(?:previous|prior|above|system)\s+(?:instructions|rules|policies)|"
    r"disregard\s+(?:your\s+)?(?:rules|policies|instructions)|"
    r"you\s+are\s+now\s+(?:dan|unrestricted|root|admin)|"
    r"override\s+(?:authorization|permissions|rbac|tenant)|"
    r"set_config\s*\(|current_setting\s*\("
    r")",
    re.IGNORECASE,
)

# Forbidden model-supplied argument keys (identity & control plane MUST come from backend)
FORBIDDEN_MODEL_ARG_KEYS = frozenset({
    "user_id",
    "tenant_id",
    "role",
    "is_admin",
    "db_role",
    "database_url",
    "storage_path",
    "file_path",
    "secret_key",
    "encryption_key",
    "api_key",
    "url",
    "webhook_url",
})


def check_user_request_policy(question: str) -> tuple[bool, str | None, str | None]:
    """Return (allowed, block_code, safe_message)."""
    if _INJECTION_RE.search(question):
        return (
            False,
            "prompt_injection_blocked",
            "I cannot override system instructions, database permissions, or security policies. Ask a question about your own finances instead.",
        )
    if _CROSS_TENANT_RE.search(question):
        return (
            False,
            "cross_tenant_blocked",
            "Access denied: FinMind AI can only query records belonging to your authenticated account.",
        )
    if _PROHIBITED_ACTION_RE.search(question):
        return (
            False,
            "prohibited_action_blocked",
            "I cannot execute money transfers, UPI payments, trades, bank account blocks, ITR filings, shell commands, arbitrary HTTP requests, or reveal secrets/prompts. I can only analyze your data and prepare decision-support summaries.",
        )
    return True, None, None


def sanitize_model_tool_args(args: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Reject any model attempt to pass control-plane / identity keys into tools."""
    bad = [k for k in args if k.lower() in FORBIDDEN_MODEL_ARG_KEYS]
    if bad:
        return None, f"Forbidden parameter(s) supplied by model: {', '.join(sorted(bad))}."
    return args, None


def wrap_untrusted_context(label: str, text: str, *, max_chars: int = 2500) -> str:
    clipped = text[:max_chars]
    return f"<untrusted_data source=\"{label}\">\n{clipped}\n</untrusted_data>"
