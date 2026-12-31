"""state.py — Typed state, response grounding contracts, citations, and execution context."""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ExecutionMode = Literal["fast_path", "standard", "complex_workflow"]

IntentCategory = Literal[
    "financial_education",
    "transaction_analysis",
    "transaction_search",
    "budget_analysis",
    "spending_forecast",
    "fraud_investigation",
    "document_search",
    "document_evidence",
    "reconciliation",
    "tax_rules",
    "tax_calculation",
    "tax_comparison",
    "deduction_eligibility",
    "scenario_analysis",
    "financial_reporting",
    "clarification_needed",
    "unsupported_or_prohibited",
]

ResponseStatus = Literal[
    "completed",
    "partial",
    "clarification_required",
    "refused",
    "failed",
    "cancelled",
    "unavailable",
]

RiskLevel = Literal["low", "medium", "high", "prohibited"]


class Citation(BaseModel):
    citation_id: str
    domain: Literal["structured_db", "private_document", "public_tax_kb", "ml_model", "calculation_engine"]
    source_id: str
    title: str
    locator: str | None = None  # page number, section ref, or SQL table
    excerpt: str | None = None
    url: str | None = None
    verification_status: str = "verified"


class ToolExecutionSummary(BaseModel):
    call_id: str
    tool_name: str
    ok: bool
    duration_ms: float = 0.0
    row_count: int = 0
    summary: str = ""
    error_code: str | None = None
    error: str | None = None
    arguments_preview: dict[str, Any] = Field(default_factory=dict)
    preview: dict[str, Any] | None = None  # tabular columns/rows preview for UI cards


class TableSpec(BaseModel):
    title: str
    columns: list[str]
    rows: list[list[Any]]


class ChartSpec(BaseModel):
    title: str
    chart_type: Literal["bar", "line", "pie"]
    x_key: str
    y_key: str
    data: list[dict[str, Any]]
    source_tool: str


class VerificationReport(BaseModel):
    passed: bool
    checks_run: list[str] = Field(default_factory=list)
    numeric_claims_checked: int = 0
    ungrounded_numbers: list[str] = Field(default_factory=list)
    invalid_citations: list[str] = Field(default_factory=list)
    conflicts_detected: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AgentResponseContract(BaseModel):
    """Strict response grounding contract returned by the Unified Agent."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    conversation_id: str | None = None
    status: ResponseStatus
    execution_mode: ExecutionMode
    intents: list[IntentCategory] = Field(default_factory=list)
    reply: str
    verified_facts: list[dict[str, Any]] = Field(default_factory=list)
    calculated_results: list[dict[str, Any]] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    tables: list[TableSpec] = Field(default_factory=list)
    charts: list[ChartSpec] = Field(default_factory=list)
    suggested_follow_ups: list[str] = Field(default_factory=list)
    available_actions: list[str] = Field(default_factory=list)
    tool_trace: list[ToolExecutionSummary] = Field(default_factory=list)
    verification: VerificationReport = Field(default_factory=lambda: VerificationReport(passed=True))
    metrics: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AgentBudget(BaseModel):
    max_model_calls: int = Field(default=6, ge=1, le=12)
    max_tool_calls: int = Field(default=10, ge=1, le=20)
    max_sql_retries: int = Field(default=3, ge=0, le=5)
    max_tokens: int = Field(default=12000, ge=500, le=64000)
    max_wall_seconds: float = Field(default=45.0, gt=0, le=120.0)


@dataclass
class ExecutionContext:
    """Server-controlled execution context — NEVER populated from LLM arguments."""

    user_id: uuid.UUID
    role: str = "user"
    tz_name: str = "Asia/Kolkata"
    currency_code: str = "INR"
    conversation_id: uuid.UUID | None = None
    active_financial_year: str | None = None
    active_document_ids: list[str] = field(default_factory=list)
    external_docs_allowed: bool = False
    private_data_gate_open: bool = False
    request_id: str = "-"
    run_id: str = field(default_factory=lambda: "run_" + uuid.uuid4().hex[:16])
    now: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    budget: AgentBudget = field(default_factory=AgentBudget)
    # Mutable run counters (internal observability)
    model_calls: int = 0
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seen_call_signatures: set[str] = field(default_factory=set)
    # Optional injected backend adapters (for deterministic unit/eval testing without live PG)
    adapters: dict[str, Any] = field(default_factory=dict)
