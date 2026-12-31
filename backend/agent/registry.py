"""registry.py — Typed, permission-checked, timeout-bounded tool registry for the Unified Financial Agent."""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from backend.agent.policies import sanitize_model_tool_args
from backend.agent.state import Citation, ExecutionContext, ToolExecutionSummary

ToolMode = Literal["read", "write"]
Sensitivity = Literal["public", "internal", "private_financial", "restricted_pii"]

ToolHandler = Callable[[ExecutionContext, BaseModel], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    domain: str
    description: str
    input_model: type[BaseModel]
    handler: ToolHandler
    mode: ToolMode = "read"
    sensitivity: Sensitivity = "private_financial"
    required_role: Literal["user", "admin"] = "user"
    timeout_seconds: float = 8.0
    retryable: bool = False
    max_output_chars: int = 8000
    audit_required: bool = False
    requires_external_docs_consent: bool = False


class ToolExecutionError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _extract_citations(tool_name: str, payload: dict[str, Any]) -> list[Citation]:
    raw = payload.get("citations")
    if isinstance(raw, list):
        out: list[Citation] = []
        for item in raw:
            if isinstance(item, Citation):
                out.append(item)
            elif isinstance(item, dict):
                try:
                    out.append(Citation(**item))
                except Exception:
                    continue
        return out
    return []


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"Duplicate tool registration: {spec.name}")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def list_specs(self, *, role: str = "user", include_restricted: bool = False) -> list[ToolSpec]:
        out: list[ToolSpec] = []
        for s in self._tools.values():
            if s.required_role == "admin" and role != "admin":
                continue
            if not include_restricted and s.sensitivity == "restricted_pii":
                continue
            out.append(s)
        return out

    def export_openai_tools(self, *, role: str = "user", allowed_names: set[str] | None = None) -> list[dict[str, Any]]:
        schemas: list[dict[str, Any]] = []
        for spec in self.list_specs(role=role, include_restricted=True):
            if allowed_names is not None and spec.name not in allowed_names:
                continue
            schema = spec.input_model.model_json_schema()
            schema.pop("title", None)
            props = schema.get("properties")
            if isinstance(props, dict):
                hidden = [k for k, v in props.items() if isinstance(v, dict) and v.get("x-llm-hidden")]
                for k in hidden:
                    props.pop(k, None)
                if "required" in schema and isinstance(schema["required"], list):
                    schema["required"] = [k for k in schema["required"] if k not in hidden]
            schemas.append(
                {
                    "type": "function",
                    "function": {
                        "name": spec.name,
                        "description": spec.description,
                        "parameters": schema,
                    },
                }
            )
        return schemas

    async def execute(
        self,
        ctx: ExecutionContext,
        call_id: str,
        tool_name: str,
        raw_args: dict[str, Any] | str,
    ) -> tuple[dict[str, Any], ToolExecutionSummary, list[Citation]]:
        started = time.perf_counter()

        spec = self._tools.get(tool_name)
        if spec is None:
            return (
                {"error": f"Unknown tool '{tool_name}'."},
                ToolExecutionSummary(
                    call_id=call_id, tool_name=tool_name, ok=False,
                    error_code="unknown_tool", error=f"Unknown tool '{tool_name}'.",
                ),
                [],
            )

        if ctx.cancel_event.is_set():
            return (
                {"error": "Execution cancelled."},
                ToolExecutionSummary(call_id=call_id, tool_name=tool_name, ok=False, error_code="cancelled", error="Cancelled"),
                [],
            )

        if spec.required_role == "admin" and ctx.role != "admin":
            return (
                {"error": "Forbidden: administrator role required."},
                ToolExecutionSummary(
                    call_id=call_id, tool_name=tool_name, ok=False,
                    error_code="forbidden", error="Administrator permission required.",
                ),
                [],
            )

        if ctx.tool_calls >= ctx.budget.max_tool_calls:
            return (
                {"error": "Tool-call budget exceeded."},
                ToolExecutionSummary(
                    call_id=call_id, tool_name=tool_name, ok=False,
                    error_code="budget_exceeded", error="Maximum tool calls reached for this run.",
                ),
                [],
            )

        # Parse JSON if raw string
        if isinstance(raw_args, str):
            try:
                parsed_args = json.loads(raw_args or "{}")
            except ValueError:
                return (
                    {"error": "Tool arguments must be valid JSON object."},
                    ToolExecutionSummary(
                        call_id=call_id, tool_name=tool_name, ok=False,
                        error_code="invalid_json", error="Arguments were not valid JSON.",
                    ),
                    [],
                )
        else:
            parsed_args = raw_args

        if not isinstance(parsed_args, dict):
            return (
                {"error": "Tool arguments must be a JSON object."},
                ToolExecutionSummary(
                    call_id=call_id, tool_name=tool_name, ok=False,
                    error_code="invalid_args", error="Arguments must be a JSON object.",
                ),
                [],
            )

        # Hard control-plane key rejection BEFORE schema validation
        clean_args, bad_msg = sanitize_model_tool_args(parsed_args)
        if bad_msg is not None or clean_args is None:
            return (
                {"error": bad_msg or "Forbidden argument."},
                ToolExecutionSummary(
                    call_id=call_id, tool_name=tool_name, ok=False,
                    error_code="forbidden_argument", error=bad_msg,
                ),
                [],
            )

        try:
            model_input = spec.input_model.model_validate(clean_args)
        except ValidationError as exc:
            err_msg = exc.errors()[0]["msg"] if exc.errors() else "Invalid parameters"
            return (
                {"error": f"Invalid parameters for {tool_name}: {err_msg}"},
                ToolExecutionSummary(
                    call_id=call_id, tool_name=tool_name, ok=False,
                    error_code="validation_error", error=err_msg,
                ),
                [],
            )

        # Duplicate identical call loop prevention (except read-only retryable SQL fixes with changed SQL)
        sig = hashlib.sha256(f"{tool_name}:{json.dumps(model_input.model_dump(mode='json'), sort_keys=True)}".encode()).hexdigest()[:16]
        if sig in ctx.seen_call_signatures:
            return (
                {"error": f"Duplicate identical call to '{tool_name}' skipped to prevent loop."},
                ToolExecutionSummary(
                    call_id=call_id, tool_name=tool_name, ok=False,
                    error_code="duplicate_call", error="Duplicate identical tool call skipped.",
                ),
                [],
            )
        ctx.seen_call_signatures.add(sig)
        ctx.tool_calls += 1

        try:
            payload = await asyncio.wait_for(spec.handler(ctx, model_input), timeout=spec.timeout_seconds)
        except asyncio.TimeoutError:
            ms = round((time.perf_counter() - started) * 1000, 2)
            return (
                {"error": f"Tool '{tool_name}' timed out after {spec.timeout_seconds}s."},
                ToolExecutionSummary(
                    call_id=call_id, tool_name=tool_name, ok=False, duration_ms=ms,
                    error_code="timeout", error=f"Timed out after {spec.timeout_seconds}s.",
                ),
                [],
            )
        except ToolExecutionError as exc:
            ms = round((time.perf_counter() - started) * 1000, 2)
            return (
                {"error": exc.message, "error_code": exc.code},
                ToolExecutionSummary(
                    call_id=call_id, tool_name=tool_name, ok=False, duration_ms=ms,
                    error_code=exc.code, error=exc.message,
                ),
                [],
            )
        except Exception as exc:
            ms = round((time.perf_counter() - started) * 1000, 2)
            safe_err = f"{type(exc).__name__}"
            return (
                {"error": f"Tool '{tool_name}' failed ({safe_err})."},
                ToolExecutionSummary(
                    call_id=call_id, tool_name=tool_name, ok=False, duration_ms=ms,
                    error_code="execution_error", error=safe_err,
                ),
                [],
            )

        ms = round((time.perf_counter() - started) * 1000, 2)
        citations = _extract_citations(tool_name, payload)
        row_count = int(payload.get("row_count", len(payload.get("rows", payload.get("items", payload.get("hits", []))))) or 0)
        preview = payload.get("preview")
        safe_payload = dict(payload)
        safe_payload.pop("citations", None)

        serialized = json.dumps(safe_payload, default=str)
        if len(serialized) > spec.max_output_chars:
            safe_payload = {"truncated": True, "summary": safe_payload.get("summary", ""), "excerpt": serialized[: spec.max_output_chars - 200]}

        return (
            safe_payload,
            ToolExecutionSummary(
                call_id=call_id,
                tool_name=tool_name,
                ok=True,
                duration_ms=ms,
                row_count=row_count,
                summary=str(payload.get("summary", f"{row_count} item(s)"))[:200],
                arguments_preview={k: str(v)[:120] for k, v in model_input.model_dump(mode="json").items() if v is not None},
                preview=preview if isinstance(preview, dict) else None,
            ),
            citations,
        )
