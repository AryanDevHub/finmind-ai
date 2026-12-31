"""api.py — Authenticated, tenant-isolated /api/agent/* REST + SSE endpoints."""
from __future__ import annotations

import asyncio
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.agent import AGENT_VERSION, PROMPT_VERSION, TOOL_REGISTRY_VERSION
from backend.agent.memory import DEFAULT_CONVERSATION_STORE
from backend.agent.providers.groq_provider import GroqProvider
from backend.agent.runtime import run_unified_agent
from backend.agent.state import ExecutionContext
from backend.agent.streaming import SSEStreamSequencer
from backend.agent.tools.catalog import build_default_registry
from backend.auth import CurrentUser, get_current_user
from backend.settings import get_settings

router = APIRouter(prefix="/api/agent", tags=["unified-agent"])

UserDep = Annotated[CurrentUser, Depends(get_current_user)]

_ACTIVE_CANCELS: dict[str, tuple[str, asyncio.Event]] = {}
_FEEDBACK_LOG: list[dict[str, Any]] = []
_REGISTRY = build_default_registry()


class ConversationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] = "New Financial Analysis"
    active_financial_year: Annotated[str, StringConstraints(pattern=r"^FY\s*\d{4}-\d{2}$")] | None = None


class ConversationRenameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class AgentRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    conversation_id: str | None = None
    active_financial_year: Annotated[str, StringConstraints(pattern=r"^FY\s*\d{4}-\d{2}$")] | None = None


class AgentFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: Annotated[str, StringConstraints(min_length=4, max_length=64)]
    rating: Literal["up", "down"]
    note: Annotated[str, StringConstraints(max_length=400)] | None = None


def _build_provider(request: Request) -> GroqProvider | None:
    s = get_settings()
    if getattr(request.app.state, "agent_provider", None) is not None:
        return request.app.state.agent_provider
    if not s.groq_api_key:
        return None
    return GroqProvider(s.groq_api_key, s.llm_model)


def _build_ctx(user: CurrentUser, req: AgentRunRequest, request: Request) -> ExecutionContext:
    s = get_settings()
    conv_uuid: uuid.UUID | None = None
    if req.conversation_id:
        try:
            conv_uuid = uuid.UUID(req.conversation_id)
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid conversation_id UUID.") from None
        if DEFAULT_CONVERSATION_STORE.get(user.id, str(conv_uuid)) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return ExecutionContext(
        user_id=user.id,
        role=user.role,
        tz_name=s.app_timezone,
        currency_code=s.currency_code,
        conversation_id=conv_uuid,
        active_financial_year=req.active_financial_year,
        external_docs_allowed=s.document_external_llm_enabled,
        private_data_gate_open=s.agent_v2_private_data_enabled,
        request_id=request.headers.get("X-Request-ID", "-"),
    )


@router.get("/config")
async def agent_config(user: UserDep) -> dict[str, Any]:
    s = get_settings()
    return {
        "agent_version": AGENT_VERSION,
        "prompt_version": PROMPT_VERSION,
        "tool_registry_version": TOOL_REGISTRY_VERSION,
        "private_data_gate_open": s.agent_v2_private_data_enabled,
        "external_docs_allowed": s.document_external_llm_enabled,
        "provider_configured": bool(s.groq_api_key),
        "model": s.llm_model,
        "tool_count": len(_REGISTRY.list_specs(role=user.role)),
        "tools": [{"name": t.name, "domain": t.domain, "mode": t.mode, "sensitivity": t.sensitivity} for t in _REGISTRY.list_specs(role=user.role)],
    }


@router.get("/conversations")
async def list_conversations(user: UserDep) -> dict[str, Any]:
    items = [DEFAULT_CONVERSATION_STORE.summary_dict(c) for c in DEFAULT_CONVERSATION_STORE.list_for_user(user.id)]
    return {"items": items}


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
async def create_conversation(req: ConversationCreateRequest, user: UserDep) -> dict[str, Any]:
    rec = DEFAULT_CONVERSATION_STORE.create(user.id, req.title, active_fy=req.active_financial_year)
    return DEFAULT_CONVERSATION_STORE.summary_dict(rec)


@router.get("/conversations/{conv_id}")
async def get_conversation(conv_id: str, user: UserDep) -> dict[str, Any]:
    rec = DEFAULT_CONVERSATION_STORE.get(user.id, conv_id)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return {
        **DEFAULT_CONVERSATION_STORE.summary_dict(rec),
        "messages": [
            {"id": m.id, "role": m.role, "content": m.content, "origin": m.origin, "run_id": m.run_id, "created_at": m.created_at}
            for m in rec.messages
        ],
    }


@router.post("/conversations/{conv_id}/rename")
async def rename_conversation(conv_id: str, req: ConversationRenameRequest, user: UserDep) -> dict[str, Any]:
    rec = DEFAULT_CONVERSATION_STORE.rename(user.id, conv_id, req.title)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return DEFAULT_CONVERSATION_STORE.summary_dict(rec)


@router.delete("/conversations/{conv_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(conv_id: str, user: UserDep) -> None:
    if not DEFAULT_CONVERSATION_STORE.delete(user.id, conv_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")


@router.post("/run")
async def run_agent_endpoint(req: AgentRunRequest, request: Request, user: UserDep) -> dict[str, Any]:
    ctx = _build_ctx(user, req, request)
    _ACTIVE_CANCELS[ctx.run_id] = (str(user.id), ctx.cancel_event)
    try:
        res = await run_unified_agent(ctx=ctx, question=req.message, provider=_build_provider(request), registry=_REGISTRY)
        return res.model_dump(mode="json")
    finally:
        _ACTIVE_CANCELS.pop(ctx.run_id, None)


@router.post("/stream")
async def stream_agent_endpoint(req: AgentRunRequest, request: Request, user: UserDep) -> StreamingResponse:
    ctx = _build_ctx(user, req, request)
    seq = SSEStreamSequencer(run_id=ctx.run_id)
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def _on_event(ev: str, data: dict[str, Any]) -> None:
        await queue.put(seq.emit(ev, data))  # type: ignore[arg-type]

    async def _runner() -> None:
        _ACTIVE_CANCELS[ctx.run_id] = (str(user.id), ctx.cancel_event)
        try:
            await run_unified_agent(
                ctx=ctx,
                question=req.message,
                provider=_build_provider(request),
                registry=_REGISTRY,
                on_event=_on_event,
            )
        except asyncio.CancelledError:
            ctx.cancel_event.set()
            await queue.put(seq.emit("run_cancelled", {"reason": "Client disconnected"}))
        finally:
            _ACTIVE_CANCELS.pop(ctx.run_id, None)
            await queue.put(None)

    async def _gen():
        task = asyncio.create_task(_runner())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield item
        finally:
            if not task.done():
                ctx.cancel_event.set()
                task.cancel()

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/cancel/{run_id}")
async def cancel_run(run_id: str, user: UserDep) -> dict[str, str]:
    entry = _ACTIVE_CANCELS.get(run_id)
    if entry is None or entry[0] != str(user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Active run not found")
    entry[1].set()
    return {"status": "cancel_requested", "run_id": run_id}


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
async def submit_feedback(req: AgentFeedbackRequest, user: UserDep) -> dict[str, str]:
    _FEEDBACK_LOG.append({"user_id": str(user.id), "run_id": req.run_id, "rating": req.rating, "note": req.note})
    if len(_FEEDBACK_LOG) > 500:
        del _FEEDBACK_LOG[:100]
    return {"status": "recorded"}


# ── Isolated Public Synthetic Demonstration Mode (zero private data!) ──────
_DEMO_RATE_BUCKETS: dict[str, list[float]] = {}
_DEMO_MAX_PER_MIN = 8


def _demo_adapters() -> dict[str, Any]:
    """Strictly fictional, isolated synthetic financial dataset for demonstration only."""
    from backend.documents.schemas import RetrievalHit

    return {
        "transactions": [
            {"id": "demo-tx-1", "description": "[DEMO] Swiggy Dinner", "merchant": "Swiggy", "category": "Food", "amount": "620.00", "transaction_type": "expense", "occurred_at": "2026-12-05T14:00:00+00:00", "is_flagged": False, "risk_level": "LOW", "fraud_score": 4.2},
            {"id": "demo-tx-2", "description": "[DEMO] Metro Pass", "merchant": "DMRC", "category": "Transport", "amount": "1400.00", "transaction_type": "expense", "occurred_at": "2026-12-02T09:00:00+00:00", "is_flagged": False, "risk_level": "LOW", "fraud_score": 3.0},
            {"id": "demo-tx-3", "description": "[DEMO] Unknown Merchant Transfer", "merchant": "DemoPayX", "category": "Other", "amount": "42000.00", "transaction_type": "expense", "occurred_at": "2026-12-09T23:10:00+00:00", "is_flagged": True, "risk_level": "HIGH", "fraud_score": 84.5},
            {"id": "demo-tx-4", "description": "[DEMO] Monthly Salary Credit", "merchant": "ExampleTech Pvt Ltd", "category": "Salary", "amount": "125000.00", "transaction_type": "income", "occurred_at": "2026-12-01T09:00:00+00:00", "is_flagged": False, "risk_level": "LOW", "fraud_score": 1.0},
        ],
        "budgets": [
            {"category": "Food", "month": "2026-12", "limit_amount": "5000.00", "spent_amount": "620.00"},
            {"category": "Other", "month": "2026-12", "limit_amount": "10000.00", "spent_amount": "42000.00"},
        ],
        "documents": [
            {"id": "demo-doc-1", "original_filename": "SYNTHETIC_Form16_FY2526.pdf", "doc_type": "form16", "financial_year": "FY 2025-26", "status": "COMPLETED"},
        ],
        "doc_chunks": [
            RetrievalHit(
                chunk_id="demo-c1", document_id="demo-doc-1", doc_title="SYNTHETIC_Form16_FY2526.pdf",
                doc_type="form16", financial_year="FY 2025-26", page_number=1, section_type="text",
                text="SYNTHETIC DEMO — NOT AN OFFICIAL DOCUMENT. Gross Salary Rs 15,00,000. TDS Deducted Rs 1,24,800.",
                score=0.0, retrieval_mode="keyword",
            ),
        ],
        "facts": [
            {"id": "demo-f1", "document_id": "demo-doc-1", "doc_title": "SYNTHETIC_Form16_FY2526.pdf", "field_key": "gross_salary", "amount": "1500000", "financial_year": "FY 2025-26", "page_number": 1, "quote": "Gross Salary Rs 15,00,000"},
            {"id": "demo-f2", "document_id": "demo-doc-1", "doc_title": "SYNTHETIC_Form16_FY2526.pdf", "field_key": "tds_deducted", "amount": "124800", "financial_year": "FY 2025-26", "page_number": 1, "quote": "TDS Deducted Rs 1,24,800"},
        ],
        "reconciliation": [],
        "profile": {
            "financial_year": "FY 2025-26",
            "profile": {"financial_year": "FY 2025-26", "gross_salary": "1500000", "tds_paid": "124800"},
            "conflicts": [],
            "completeness": {"has_conflicts": False, "is_synthetic_demo": True},
        },
    }


@router.post("/demo/run")
async def run_synthetic_demo(req: AgentRunRequest, request: Request) -> dict[str, Any]:
    """Clearly labelled synthetic-data agent demo. Rate-limited, isolated, zero private data access."""
    import time
    from datetime import datetime, timezone

    client_ip = request.client.host if request.client else "unknown"
    now_ts = time.time()
    bucket = [t for t in _DEMO_RATE_BUCKETS.get(client_ip, []) if now_ts - t < 60.0]
    if len(bucket) >= _DEMO_MAX_PER_MIN:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demo rate limit exceeded (max 8/min).")
    bucket.append(now_ts)
    _DEMO_RATE_BUCKETS[client_ip] = bucket

    s = get_settings()
    provider = _build_provider(request)
    demo_ctx = ExecutionContext(
        user_id=uuid.UUID("00000000-0000-0000-0000-00000000d300"),
        role="user",
        tz_name=s.app_timezone,
        currency_code=s.currency_code,
        active_financial_year=req.active_financial_year or "FY 2025-26",
        external_docs_allowed=False,
        private_data_gate_open=False,  # Demo NEVER touches real DB!
        now=datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc),
        adapters=_demo_adapters(),
    )
    res = await run_unified_agent(ctx=demo_ctx, question=req.message, provider=provider, registry=_REGISTRY)
    out = res.model_dump(mode="json")
    out["demo_mode"] = True
    out["live_llm_used"] = provider is not None and res.execution_mode == "standard" and res.status not in ("unavailable",)
    out["demo_notice"] = "SYNTHETIC DEMO DATA ONLY — NOT REAL FINANCIAL RECORDS."
    return out
