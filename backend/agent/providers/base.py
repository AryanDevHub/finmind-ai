"""base.py — Lightweight model-provider Protocol with capability discovery & usage reporting."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


class ProviderError(RuntimeError):
    """Transient provider error (retryable with backoff)."""


class ProviderUnavailable(ProviderError):
    """Permanent provider problem (missing key, unsupported model, permission denied)."""


@dataclass(frozen=True, slots=True)
class ProviderCapabilities:
    name: str
    model: str
    supports_tools: bool = True
    supports_structured_output: bool = True
    supports_streaming: bool = False
    supports_parallel_calls: bool = True
    max_context_tokens: int = 32768
    is_external: bool = True


@dataclass(frozen=True, slots=True)
class ProviderToolCall:
    id: str
    name: str
    arguments: str  # raw JSON string


@dataclass(frozen=True, slots=True)
class ProviderResponse:
    content: str | None
    tool_calls: list[ProviderToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    latency_ms: float = 0.0


class ModelProvider(Protocol):
    capabilities: ProviderCapabilities

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        timeout: float = 30.0,
    ) -> ProviderResponse: ...
