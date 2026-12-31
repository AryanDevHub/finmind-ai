"""groq_provider.py — Groq adapter implementing ModelProvider with safe error mapping & usage capture."""
from __future__ import annotations

import time
from typing import Any

from backend.agent.providers.base import (
    ProviderCapabilities,
    ProviderError,
    ProviderResponse,
    ProviderToolCall,
    ProviderUnavailable,
)


class GroqProvider:
    def __init__(self, api_key: str, model: str = "openai/gpt-oss-120b", timeout: float = 30.0) -> None:
        from groq import AsyncGroq  # lazy import keeps unit tests & offline tooling lean

        self._client = AsyncGroq(api_key=api_key, timeout=timeout, max_retries=1)
        self._model = model
        self._timeout = timeout
        self.capabilities = ProviderCapabilities(
            name="groq",
            model=model,
            supports_tools=True,
            supports_structured_output=True,
            supports_streaming=False,
            supports_parallel_calls=True,
            max_context_tokens=131072 if "gpt-oss" in model else 32768,
            is_external=True,
        )

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        timeout: float | None = None,
    ) -> ProviderResponse:
        from groq import AuthenticationError, NotFoundError, PermissionDeniedError

        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": 0.1,
            "max_completion_tokens": 2000,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if "gpt-oss" in self._model:
            kwargs["reasoning_effort"] = "low"

        started = time.perf_counter()
        try:
            resp = await self._client.chat.completions.create(**kwargs)
        except (AuthenticationError, NotFoundError, PermissionDeniedError) as exc:
            raise ProviderUnavailable(f"{type(exc).__name__}: {exc}") from exc
        except Exception as exc:
            raise ProviderError(f"{type(exc).__name__}: {exc}") from exc

        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        msg = resp.choices[0].message
        calls = [
            ProviderToolCall(tc.id, tc.function.name, tc.function.arguments or "{}")
            for tc in (getattr(msg, "tool_calls", None) or [])
        ]
        usage = getattr(resp, "usage", None)
        return ProviderResponse(
            content=msg.content,
            tool_calls=calls,
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
            model=self._model,
            latency_ms=elapsed_ms,
        )
