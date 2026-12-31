"""catalog.py — Unified typed financial tool registry reusing Phase 1–3 backend services.

Every tool strictly reads `user_id` from `ExecutionContext` (never from model arguments).
When live PostgreSQL/Redis is unavailable and no synthetic adapter is injected, tools fail
cleanly with `ToolExecutionError('dependency_unavailable', ...)` — NEVER fabricated results.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, func, select
from sqlalchemy.exc import DBAPIError

from backend.agent.registry import ToolExecutionError, ToolRegistry, ToolSpec
from backend.agent.state import Citation, ExecutionContext
from backend.financial.capabilities import get_capability_matrix
from backend.financial.knowledge import get_knowledge_entry, search_tax_knowledge as _kb_search
from backend.financial.profile import build_financial_profile_from_db
from backend.financial.tax.calculator import calculate_tax as _calc_tax
from backend.financial.tax.comparison import compare_tax_regimes as _compare_tax
from backend.financial.tax.eligibility import evaluate_deduction_eligibility as _eval_elig
from backend.financial.tax.eligibility import identify_deduction_gaps as _id_gaps
from backend.financial.tax.models import TaxProfileInput, TaxRegime, TaxScenarioChange
from backend.financial.tax.registry import list_supported_tax_periods as _list_periods
from backend.financial.tax.reporting import build_tax_audit_pack_dict
from backend.financial.tax.scenarios import simulate_tax_scenario as _sim_scenario
from backend.money import to_decimal
from backend.sql_guard import MAX_ROWS, SQLGuardError, validate_and_limit
from backend.timeutil import month_bounds, month_key


# ── Helpers ────────────────────────────────────────────────────────────────
def _adapter(ctx: ExecutionContext, name: str) -> Any | None:
    return ctx.adapters.get(name)


def _require_db_or_adapter(ctx: ExecutionContext, adapter_name: str) -> Any:
    ad = _adapter(ctx, adapter_name)
    if ad is not None:
        return ad
    if not ctx.private_data_gate_open:
        raise ToolExecutionError(
            "private_data_gate_closed",
            "Private database access is currently gated (AGENT_V2_PRIVATE_DATA_ENABLED=false) until live PostgreSQL/Redis integration passes.",
        )
    return None


def _jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


# ── Input Schemas ──────────────────────────────────────────────────────────
class EmptyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MonthInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    month: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


class PeriodCompareInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    month_a: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    month_b: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


class CategoryLimitInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str | None = Field(default=None, max_length=40)
    month: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    limit: int = Field(default=10, ge=1, le=50)


class TxIdInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_id: str = Field(min_length=1, max_length=64)


class SearchQueryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=300)
    limit: int = Field(default=6, ge=1, le=15)


class SqlInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sql: str = Field(min_length=6, max_length=2000)


class DocListInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_type: str | None = Field(default=None, max_length=40)
    financial_year: str | None = Field(default=None, pattern=r"^FY\s*\d{4}-\d{2}$")


class DocSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=300)
    doc_type: str | None = Field(default=None, max_length=40)
    financial_year: str | None = Field(default=None, pattern=r"^FY\s*\d{4}-\d{2}$")
    top_k: int = Field(default=6, ge=1, le=15)


class DocIdInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str = Field(min_length=1, max_length=64)


class FyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    financial_year: str = Field(default="FY 2025-26", pattern=r"^FY\s*\d{4}-\d{2}$")


class KbSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=300)
    financial_year: str | None = Field(default=None, pattern=r"^FY\s*\d{4}-\d{2}$")
    legislation: str | None = Field(default=None, max_length=80)
    include_unverified: bool = False
    top_k: int = Field(default=5, ge=1, le=10)


class KbDocInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: str = Field(min_length=1, max_length=80)


class _CompactTaxBase(BaseModel):
    """Flat, token-efficient tax args — always validated into strict internal `TaxProfileInput`."""

    model_config = ConfigDict(extra="forbid")
    financial_year: str | None = Field(default=None, pattern=r"^FY\s*\d{4}-\d{2}$", description="Explicit FY, e.g. 'FY 2025-26'")
    gross_salary: Decimal | None = Field(default=None, ge=Decimal("0"))
    residency_status: Literal["resident", "nri", "rnor", "unknown"] = "resident"
    age_bracket: Literal["below_60", "senior_60_79", "super_senior_80_plus"] = "below_60"
    other_income_interest: Decimal | None = Field(default=None, ge=Decimal("0"))
    deduction_80c: Decimal | None = Field(default=None, ge=Decimal("0"))
    deduction_80d_self: Decimal | None = Field(default=None, ge=Decimal("0"))
    deduction_80d_parents: Decimal | None = Field(default=None, ge=Decimal("0"))
    nps_80ccd_1b: Decimal | None = Field(default=None, ge=Decimal("0"))
    has_capital_gains: bool = False
    has_business_income: bool = False
    tds_paid: Decimal | None = Field(default=None, ge=Decimal("0"))
    # Backward-compatible full object for existing direct API/harness callers (hidden from LLM schema)
    profile: dict[str, Any] | None = Field(default=None, json_schema_extra={"x-llm-hidden": True})


def _resolve_tax_profile(args: _CompactTaxBase) -> TaxProfileInput:
    """Construct & strictly validate internal `TaxProfileInput` from either flat LLM args or full dict."""
    if args.profile is not None:
        return TaxProfileInput.model_validate(args.profile)
    if not args.financial_year:
        raise ToolExecutionError("missing_financial_year", "Explicit financial_year is required (e.g. 'FY 2025-26').")
    return TaxProfileInput(
        financial_year=args.financial_year,
        residency_status=args.residency_status,
        age_bracket=args.age_bracket,
        gross_salary=args.gross_salary,
        other_income_interest=args.other_income_interest,
        deduction_80c=args.deduction_80c,
        deduction_80d_self=args.deduction_80d_self,
        deduction_80d_parents=args.deduction_80d_parents,
        nps_80ccd_1b=args.nps_80ccd_1b,
        has_capital_gains=args.has_capital_gains,
        has_business_income=args.has_business_income,
        tds_paid=args.tds_paid,
    )


class TaxCalcInput(_CompactTaxBase):
    regime: TaxRegime = "new"
    allow_requires_review: bool = False


class TaxCmpInput(_CompactTaxBase):
    allow_requires_review: bool = False


class TaxEligInput(_CompactTaxBase):
    selected_regime: TaxRegime = "old"
    allow_requires_review: bool = False


class TaxSimInput(_CompactTaxBase):
    baseline_regime: TaxRegime = "new"
    change: TaxScenarioChange
    allow_requires_review: bool = False


# ── Transaction Handlers ───────────────────────────────────────────────────
async def _h_aggregate_spending(ctx: ExecutionContext, args: CategoryLimitInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "transactions")
    month = args.month or month_key(ctx.now)
    if ad is not None:
        rows = [
            t for t in ad
            if t.get("transaction_type") == "expense"
            and str(t.get("occurred_at", "")).startswith(month)
            and (not args.category or str(t.get("category", "")).lower() == args.category.lower())
        ]
        total = sum((to_decimal(str(t["amount"])) or Decimal("0")) for t in rows)
        by_cat: dict[str, Decimal] = {}
        for r in rows:
            c = str(r.get("category", "Other"))
            by_cat[c] = by_cat.get(c, Decimal("0")) + (to_decimal(str(r["amount"])) or Decimal("0"))
        ranked = sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)
        return {
            "month": month,
            "category": args.category,
            "total_spent": str(total),
            "currency": ctx.currency_code,
            "row_count": len(rows),
            "by_category": [[k, str(v)] for k, v in ranked],
            "summary": f"Spent ₹{total:,.2f} across {len(rows)} expense(s) in {month}",
            "preview": {"columns": ["category", "total"], "rows": [[k, str(v)] for k, v in ranked[:5]]},
            "citations": [
                Citation(
                    citation_id=f"tx_agg_{month}",
                    domain="structured_db",
                    source_id="agent_transactions",
                    title="Transaction Ledger",
                    locator=f"month={month}" + (f", category={args.category}" if args.category else ""),
                    excerpt=f"Total ₹{total:,.2f} ({len(rows)} txns)",
                )
            ],
        }

    from backend.database import Transaction, get_sessionmaker

    start, end = month_bounds(month)
    async with get_sessionmaker()() as session:
        q = select(Transaction.category, func.sum(Transaction.amount), func.count()).where(
            Transaction.user_id == ctx.user_id,
            Transaction.transaction_type == "expense",
            Transaction.occurred_at >= start,
            Transaction.occurred_at < end,
        )
        if args.category:
            q = q.where(Transaction.category == args.category)
        q = q.group_by(Transaction.category).order_by(desc(func.sum(Transaction.amount)))
        res = (await session.execute(q)).all()
    total = sum((Decimal(str(r[1])) for r in res), Decimal("0"))
    cnt = sum(int(r[2]) for r in res)
    ranked_rows = [[str(r[0]), str(r[1])] for r in res]
    return {
        "month": month,
        "category": args.category,
        "total_spent": str(total),
        "currency": ctx.currency_code,
        "row_count": cnt,
        "by_category": ranked_rows,
        "summary": f"Spent ₹{total:,.2f} across {cnt} expense(s) in {month}",
        "preview": {"columns": ["category", "total"], "rows": ranked_rows[:5]},
        "citations": [
            Citation(
                citation_id=f"tx_agg_{month}",
                domain="structured_db",
                source_id="transactions",
                title="PostgreSQL Transaction Ledger",
                locator=f"month={month}",
                excerpt=f"Total ₹{total:,.2f} ({cnt} txns)",
            )
        ],
    }


async def _h_query_transactions(ctx: ExecutionContext, args: CategoryLimitInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "transactions")
    if ad is not None:
        rows = [
            t for t in ad
            if (not args.category or str(t.get("category", "")).lower() == args.category.lower())
            and (not args.month or str(t.get("occurred_at", "")).startswith(args.month))
        ][: args.limit]
        table_rows = [[str(r.get("occurred_at", ""))[:10], r.get("description"), r.get("category"), str(r.get("amount")), r.get("transaction_type")] for r in rows]
        return {
            "rows": rows,
            "row_count": len(rows),
            "summary": f"{len(rows)} transaction(s) returned",
            "preview": {"columns": ["date", "description", "category", "amount", "type"], "rows": table_rows[:5]},
        }
    from backend.database import Transaction, get_sessionmaker

    async with get_sessionmaker()() as session:
        q = select(Transaction).where(Transaction.user_id == ctx.user_id)
        if args.category:
            q = q.where(Transaction.category == args.category)
        if args.month:
            start, end = month_bounds(args.month)
            q = q.where(Transaction.occurred_at >= start, Transaction.occurred_at < end)
        q = q.order_by(Transaction.occurred_at.desc()).limit(args.limit)
        txs = (await session.execute(q)).scalars().all()
    items = [
        {"id": str(t.id), "date": t.occurred_at.date().isoformat(), "description": t.description, "merchant": t.merchant, "category": t.category, "amount": str(t.amount), "transaction_type": t.transaction_type, "is_flagged": t.is_flagged, "risk_level": t.risk_level}
        for t in txs
    ]
    return {
        "rows": items,
        "row_count": len(items),
        "summary": f"{len(items)} transaction(s) returned",
        "preview": {"columns": ["date", "description", "category", "amount"], "rows": [[i["date"], i["description"], i["category"], i["amount"]] for i in items[:5]]},
    }


async def _h_get_tx_details(ctx: ExecutionContext, args: TxIdInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "transactions")
    if ad is not None:
        match = next((t for t in ad if str(t.get("id")) == args.transaction_id), None)
        if match is None:
            raise ToolExecutionError("not_found", "Transaction not found for this account.")
        return {"transaction": match, "row_count": 1, "summary": f"Transaction {args.transaction_id}"}
    from backend.database import Transaction, get_sessionmaker

    try:
        tid = uuid.UUID(args.transaction_id)
    except ValueError as exc:
        raise ToolExecutionError("invalid_id", "Invalid transaction UUID.") from exc
    async with get_sessionmaker()() as session:
        t = (await session.execute(select(Transaction).where(Transaction.id == tid, Transaction.user_id == ctx.user_id))).scalar_one_or_none()
    if t is None:
        raise ToolExecutionError("not_found", "Transaction not found for this account.")
    return {
        "transaction": {"id": str(t.id), "description": t.description, "merchant": t.merchant, "amount": str(t.amount), "category": t.category, "type": t.transaction_type, "occurred_at": t.occurred_at.isoformat(), "fraud_score": t.fraud_score, "risk_level": t.risk_level, "is_flagged": t.is_flagged, "fraud_factors": t.fraud_factors},
        "row_count": 1,
        "summary": f"{t.description} (₹{t.amount})",
    }


async def _h_compare_periods(ctx: ExecutionContext, args: PeriodCompareInput) -> dict[str, Any]:
    a = await _h_aggregate_spending(ctx, CategoryLimitInput(month=args.month_a))
    b = await _h_aggregate_spending(ctx, CategoryLimitInput(month=args.month_b))
    tot_a = Decimal(a["total_spent"])
    tot_b = Decimal(b["total_spent"])
    diff = tot_b - tot_a
    pct = str(round((diff / tot_a) * Decimal("100"), 1)) if tot_a > 0 else None
    cat_a = {k: Decimal(v) for k, v in a["by_category"]}
    cat_b = {k: Decimal(v) for k, v in b["by_category"]}
    changes = sorted(
        [(c, str(cat_a.get(c, Decimal("0"))), str(cat_b.get(c, Decimal("0"))), str(cat_b.get(c, Decimal("0")) - cat_a.get(c, Decimal("0")))) for c in set(cat_a) | set(cat_b)],
        key=lambda x: abs(Decimal(x[3])),
        reverse=True,
    )
    return {
        "month_a": args.month_a,
        "total_a": str(tot_a),
        "month_b": args.month_b,
        "total_b": str(tot_b),
        "delta": str(diff),
        "delta_pct": pct,
        "category_changes": changes,
        "row_count": len(changes),
        "summary": f"{args.month_a}: ₹{tot_a:,.2f} vs {args.month_b}: ₹{tot_b:,.2f} (Δ ₹{diff:+,.2f})",
        "preview": {"columns": ["category", args.month_a, args.month_b, "delta"], "rows": [list(c) for c in changes[:5]]},
        "citations": [
            Citation(citation_id=f"cmp_{args.month_a}_{args.month_b}", domain="structured_db", source_id="agent_transactions", title="Period Spend Comparison", locator=f"{args.month_a} vs {args.month_b}"),
        ],
    }


async def _h_top_merchants(ctx: ExecutionContext, args: CategoryLimitInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "transactions")
    month = args.month or month_key(ctx.now)
    if ad is not None:
        by_m: dict[str, Decimal] = {}
        for t in ad:
            if t.get("transaction_type") != "expense" or not str(t.get("occurred_at", "")).startswith(month):
                continue
            m = str(t.get("merchant") or t.get("description") or "Unknown")
            by_m[m] = by_m.get(m, Decimal("0")) + (to_decimal(str(t["amount"])) or Decimal("0"))
        ranked = sorted(by_m.items(), key=lambda kv: kv[1], reverse=True)[: args.limit]
        return {"month": month, "merchants": [[k, str(v)] for k, v in ranked], "row_count": len(ranked), "summary": f"Top {len(ranked)} merchant(s) in {month}", "preview": {"columns": ["merchant", "total"], "rows": [[k, str(v)] for k, v in ranked[:5]]}}
    from backend.database import Transaction, get_sessionmaker

    start, end = month_bounds(month)
    label = func.coalesce(Transaction.merchant, Transaction.description)
    async with get_sessionmaker()() as session:
        rows = (await session.execute(select(label, func.sum(Transaction.amount)).where(Transaction.user_id == ctx.user_id, Transaction.transaction_type == "expense", Transaction.occurred_at >= start, Transaction.occurred_at < end).group_by(label).order_by(desc(func.sum(Transaction.amount))).limit(args.limit))).all()
    out = [[str(r[0]), str(r[1])] for r in rows]
    return {"month": month, "merchants": out, "row_count": len(out), "summary": f"Top {len(out)} merchant(s) in {month}", "preview": {"columns": ["merchant", "total"], "rows": out[:5]}}


async def _h_income_expense_summary(ctx: ExecutionContext, args: MonthInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "transactions")
    month = args.month or month_key(ctx.now)
    if ad is not None:
        inc = sum((to_decimal(str(t["amount"])) or Decimal("0")) for t in ad if t.get("transaction_type") == "income" and str(t.get("occurred_at", "")).startswith(month))
        exp = sum((to_decimal(str(t["amount"])) or Decimal("0")) for t in ad if t.get("transaction_type") == "expense" and str(t.get("occurred_at", "")).startswith(month))
    else:
        from backend.database import Transaction, get_sessionmaker

        start, end = month_bounds(month)
        async with get_sessionmaker()() as session:
            rows = (await session.execute(select(Transaction.transaction_type, func.sum(Transaction.amount)).where(Transaction.user_id == ctx.user_id, Transaction.occurred_at >= start, Transaction.occurred_at < end).group_by(Transaction.transaction_type))).all()
        d = {str(r[0]): Decimal(str(r[1])) for r in rows}
        inc, exp = d.get("income", Decimal("0")), d.get("expense", Decimal("0"))
    net = inc - exp
    return {
        "month": month, "income": str(inc), "expense": str(exp), "net_cashflow": str(net), "currency": ctx.currency_code, "row_count": 2,
        "summary": f"{month} — Income ₹{inc:,.2f}, Expense ₹{exp:,.2f}, Net ₹{net:+,.2f}",
        "preview": {"columns": ["metric", "amount"], "rows": [["Income", str(inc)], ["Expense", str(exp)], ["Net Cashflow", str(net)]]},
        "citations": [Citation(citation_id=f"cf_{month}", domain="structured_db", source_id="agent_transactions", title="Cashflow Summary", locator=f"month={month}")],
    }


async def _h_find_flagged(ctx: ExecutionContext, args: CategoryLimitInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "transactions")
    if ad is not None:
        flagged = [t for t in ad if t.get("is_flagged") or t.get("risk_level") in ("HIGH", "CRITICAL")][: args.limit]
        return {"items": flagged, "row_count": len(flagged), "summary": f"{len(flagged)} flagged transaction(s)", "preview": {"columns": ["description", "amount", "risk_level", "fraud_score"], "rows": [[f.get("description"), str(f.get("amount")), f.get("risk_level"), f.get("fraud_score")] for f in flagged[:5]]}}
    from backend.database import Transaction, get_sessionmaker

    async with get_sessionmaker()() as session:
        rows = (await session.execute(select(Transaction).where(Transaction.user_id == ctx.user_id, Transaction.is_flagged.is_(True)).order_by(Transaction.fraud_score.desc()).limit(args.limit))).scalars().all()
    items = [{"id": str(t.id), "description": t.description, "amount": str(t.amount), "risk_level": t.risk_level, "fraud_score": t.fraud_score, "fraud_factors": t.fraud_factors} for t in rows]
    return {"items": items, "row_count": len(items), "summary": f"{len(items)} flagged transaction(s)", "preview": {"columns": ["description", "amount", "risk_level", "fraud_score"], "rows": [[i["description"], i["amount"], i["risk_level"], i["fraud_score"]] for i in items[:5]]}}


async def _h_search_transactions(ctx: ExecutionContext, args: SearchQueryInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "transactions")
    if ad is not None:
        ql = args.query.lower()
        tokens = [w for w in ql.split() if len(w) >= 2]
        hits = [t for t in ad if any(w in f"{t.get('description','')} {t.get('merchant','')} {t.get('category','')}".lower() for w in tokens)][: args.limit]
        return {"matches": hits, "retrieval_mode": "keyword_synthetic_adapter", "row_count": len(hits), "summary": f"{len(hits)} matching transaction(s) (keyword adapter)", "preview": {"columns": ["description", "category", "amount"], "rows": [[h.get("description"), h.get("category"), str(h.get("amount"))] for h in hits[:5]]}}
    from backend import rag
    from backend.database import get_sessionmaker

    async with get_sessionmaker()() as session:
        hits = await rag.semantic_search(session, ctx.user_id, args.query, k=args.limit)
    matches = [{"id": str(h.id), "description": h.description, "merchant": h.merchant, "category": h.category, "amount": str(h.amount), "date": h.occurred_at.date().isoformat(), "similarity": h.similarity} for h in hits]
    return {"matches": matches, "retrieval_mode": "pgvector_semantic", "row_count": len(matches), "summary": f"{len(matches)} semantic match(es)", "preview": {"columns": ["description", "category", "amount", "similarity"], "rows": [[m["description"], m["category"], m["amount"], m["similarity"]] for m in matches[:5]]}}


async def _h_run_sql(ctx: ExecutionContext, args: SqlInput) -> dict[str, Any]:
    try:
        safe_sql = validate_and_limit(args.sql)
    except SQLGuardError as exc:
        raise ToolExecutionError("sql_guard_rejected", str(exc)) from None

    sql_ad = _adapter(ctx, "sql_executor")
    if sql_ad is not None:
        return await sql_ad(ctx, safe_sql)

    if not ctx.private_data_gate_open:
        raise ToolExecutionError(
            "private_data_gate_closed",
            "Live SQL execution is gated until PostgreSQL/Redis and finmind_agent_ro role tests pass.",
        )

    from backend.database import agent_readonly_session

    try:
        async with agent_readonly_session(ctx.user_id, ctx.tz_name) as session:
            conn = await session.connection()
            res = await conn.exec_driver_sql(safe_sql)
            cols = list(res.keys())
            rows = [[_jsonable(v) for v in r] for r in res.fetchmany(MAX_ROWS)]
    except DBAPIError as exc:
        raise ToolExecutionError("sql_execution_error", str(getattr(exc, "orig", exc)).splitlines()[0][:280]) from None
    return {
        "sql": safe_sql, "columns": cols, "rows": rows, "row_count": len(rows),
        "summary": f"Validated SQL returned {len(rows)} row(s)",
        "preview": {"columns": cols, "rows": rows[:5]},
        "citations": [Citation(citation_id="sql_exec", domain="structured_db", source_id="finmind_agent_ro", title="Validated Read-Only SQL", locator=safe_sql[:120])],
    }


# ── Document & Profile Handlers ────────────────────────────────────────────
async def _h_list_docs(ctx: ExecutionContext, args: DocListInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "documents")
    if ad is not None:
        items = [d for d in ad if (not args.doc_type or d.get("doc_type") == args.doc_type) and (not args.financial_year or d.get("financial_year") == args.financial_year)]
        return {"items": items, "row_count": len(items), "summary": f"{len(items)} document(s)", "preview": {"columns": ["filename", "doc_type", "fy", "status"], "rows": [[i.get("original_filename"), i.get("doc_type"), i.get("financial_year"), i.get("status")] for i in items[:5]]}}
    from backend.database import FinancialDocument, get_sessionmaker

    async with get_sessionmaker()() as session:
        q = select(FinancialDocument).where(FinancialDocument.user_id == ctx.user_id)
        if args.doc_type:
            q = q.where(FinancialDocument.doc_type == args.doc_type)
        if args.financial_year:
            q = q.where(FinancialDocument.financial_year == args.financial_year)
        rows = (await session.execute(q.order_by(FinancialDocument.created_at.desc()).limit(50))).scalars().all()
    items = [{"id": str(d.id), "original_filename": d.original_filename, "doc_type": d.doc_type, "financial_year": d.financial_year, "status": d.status, "page_count": d.page_count} for d in rows]
    return {"items": items, "row_count": len(items), "summary": f"{len(items)} document(s)"}


async def _h_search_doc_evidence(ctx: ExecutionContext, args: DocSearchInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "doc_chunks")
    if ad is not None:
        from backend.documents.retrieval import rank_chunks_lexical

        hits = rank_chunks_lexical(args.query, ad, doc_type=args.doc_type, financial_year=args.financial_year, top_k=args.top_k)  # type: ignore[arg-type]
        cites = [Citation(citation_id=f"doc_{h.chunk_id}", domain="private_document", source_id=h.document_id, title=h.doc_title, locator=f"p.{h.page_number}", excerpt=h.text[:160], verification_status="injection_flagged" if h.has_injection_warning else "extracted") for h in hits]
        return {"hits": [h.model_dump() for h in hits], "retrieval_mode": "keyword_fallback", "row_count": len(hits), "summary": f"{len(hits)} document excerpt(s)", "citations": cites}
    from backend.database import get_sessionmaker
    from backend.documents.service import retrieve_evidence_chunks

    async with get_sessionmaker()() as session:
        hits = await retrieve_evidence_chunks(session, user_id=ctx.user_id, query=args.query, doc_type=args.doc_type, financial_year=args.financial_year, top_k=args.top_k)
    cites = [Citation(citation_id=f"doc_{h.chunk_id}", domain="private_document", source_id=h.document_id, title=h.doc_title, locator=f"p.{h.page_number}", excerpt=h.text[:160], verification_status="injection_flagged" if h.has_injection_warning else "extracted") for h in hits]
    return {"hits": [h.model_dump() for h in hits], "retrieval_mode": "keyword_latest_version", "row_count": len(hits), "summary": f"{len(hits)} document excerpt(s)", "citations": cites}


async def _h_get_doc_facts(ctx: ExecutionContext, args: FyInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "facts")
    if ad is not None:
        facts = [f for f in ad if f.get("financial_year") == args.financial_year]
        cites = [Citation(citation_id=f"fact_{f.get('id')}", domain="private_document", source_id=str(f.get("document_id", "")), title=str(f.get("doc_title", "Document")), locator=f"p.{f.get('page_number', 1)}", excerpt=str(f.get("quote", ""))[:140]) for f in facts[:10]]
        return {"facts": facts, "row_count": len(facts), "summary": f"{len(facts)} extracted fact(s) for {args.financial_year}", "citations": cites}
    from backend.database import ExtractedFinancialFact, get_sessionmaker

    async with get_sessionmaker()() as session:
        rows = (await session.execute(select(ExtractedFinancialFact).where(ExtractedFinancialFact.user_id == ctx.user_id, ExtractedFinancialFact.financial_year == args.financial_year))).scalars().all()
    items = [{"id": str(r.id), "document_id": str(r.document_id), "field_key": r.field_key, "amount": str(r.normalized_amount) if r.normalized_amount is not None else None, "confirmation_status": r.confirmation_status, "validation_status": r.validation_status} for r in rows]
    return {"facts": items, "row_count": len(items), "summary": f"{len(items)} extracted fact(s) for {args.financial_year}"}


async def _h_get_reconciliation(ctx: ExecutionContext, args: FyInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "reconciliation")
    if ad is not None:
        findings = [f for f in ad if f.get("financial_year") in (None, args.financial_year)]
        return {"findings": findings, "row_count": len(findings), "summary": f"{len(findings)} reconciliation finding(s)"}
    from backend.database import ReconciliationFinding, get_sessionmaker

    async with get_sessionmaker()() as session:
        rows = (await session.execute(select(ReconciliationFinding).where(ReconciliationFinding.user_id == ctx.user_id, ReconciliationFinding.resolution_status == "open"))).scalars().all()
    items = [{"id": str(r.id), "finding_type": r.finding_type, "severity": r.severity, "financial_year": r.financial_year, "computed_difference": str(r.computed_difference) if r.computed_difference is not None else None, "explanation": r.explanation, "suggested_action": r.suggested_action} for r in rows if r.financial_year in (None, args.financial_year)]
    return {"findings": items, "row_count": len(items), "summary": f"{len(items)} open reconciliation finding(s)"}


async def _h_get_profile(ctx: ExecutionContext, args: FyInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "profile")
    if ad is not None:
        return ad
    from backend.database import get_sessionmaker

    async with get_sessionmaker()() as session:
        return await build_financial_profile_from_db(session, user_id=ctx.user_id, financial_year=args.financial_year)


# ── Tax & Knowledge Handlers (Pure deterministic — always available!) ──────
async def _h_supported_periods(_ctx: ExecutionContext, _args: EmptyInput) -> dict[str, Any]:
    periods = _list_periods(include_unverified=True)
    return {"periods": periods, "capabilities": get_capability_matrix(), "row_count": len(periods), "summary": f"{len(periods)} tax periods defined"}


async def _h_search_kb(_ctx: ExecutionContext, args: KbSearchInput) -> dict[str, Any]:
    hits = _kb_search(args.query, financial_year=args.financial_year, legislation=args.legislation, include_unverified=args.include_unverified, top_k=args.top_k)
    cites = [Citation(citation_id=h["doc_id"], domain="public_tax_kb", source_id=h["doc_id"], title=h["title"], locator=h["section_ref"], url=h["source_url"], excerpt=h["content"][:160], verification_status=h["verification_status"]) for h in hits]
    return {"hits": hits, "retrieval_mode": "curated_manifest_lexical_fallback", "row_count": len(hits), "summary": f"{len(hits)} public tax rule(s)", "citations": cites}


async def _h_get_kb_entry(_ctx: ExecutionContext, args: KbDocInput) -> dict[str, Any]:
    entry = get_knowledge_entry(args.doc_id)
    if entry is None:
        raise ToolExecutionError("not_found", f"Knowledge entry '{args.doc_id}' not found.")
    return {
        "entry": entry, "row_count": 1, "summary": entry["title"],
        "citations": [Citation(citation_id=entry["doc_id"], domain="public_tax_kb", source_id=entry["doc_id"], title=entry["title"], locator=entry["section_ref"], url=entry["source_url"], verification_status=entry["verification_status"])],
    }


async def _h_calc_tax(_ctx: ExecutionContext, args: TaxCalcInput) -> dict[str, Any]:
    prof = _resolve_tax_profile(args)
    try:
        res = _calc_tax(prof, args.regime, allow_requires_review=args.allow_requires_review)
    except PermissionError as exc:
        raise ToolExecutionError("rule_requires_review", str(exc)) from None
    return {
        "calculation": res.model_dump(mode="json"),
        "row_count": 1,
        "summary": f"{res.regime_label} ({res.financial_year}): status={res.status}, tax=₹{res.total_tax_liability:,.0f}",
        "citations": [Citation(citation_id=res.calculation_id, domain="calculation_engine", source_id=f"{res.rule_id}@{res.rule_version}", title=res.legislation, locator=res.financial_year, url=res.source_urls[0] if res.source_urls else None, verification_status=res.rule_status)],
    }


async def _h_compare_tax(_ctx: ExecutionContext, args: TaxCmpInput) -> dict[str, Any]:
    prof = _resolve_tax_profile(args)
    try:
        res = _compare_tax(prof, allow_requires_review=args.allow_requires_review)
    except PermissionError as exc:
        raise ToolExecutionError("rule_requires_review", str(exc)) from None
    return {
        "comparison": res.model_dump(mode="json"),
        "row_count": 2,
        "summary": f"{res.financial_year} comparison: status={res.status}, recommended={res.recommended_regime}",
        "citations": [Citation(citation_id=res.comparison_id, domain="calculation_engine", source_id=f"{res.rule_id}@{res.rule_version}", title=res.legislation, locator=res.financial_year, verification_status=res.rule_status)],
    }


async def _h_eligibility(_ctx: ExecutionContext, args: TaxEligInput) -> dict[str, Any]:
    prof = _resolve_tax_profile(args)
    try:
        items = _eval_elig(prof, selected_regime=args.selected_regime, allow_requires_review=args.allow_requires_review)
    except PermissionError as exc:
        raise ToolExecutionError("rule_requires_review", str(exc)) from None
    return {"items": [i.model_dump(mode="json") for i in items], "row_count": len(items), "summary": f"{len(items)} deduction checks evaluated"}


async def _h_deduction_gaps(_ctx: ExecutionContext, args: TaxEligInput) -> dict[str, Any]:
    prof = _resolve_tax_profile(args)
    try:
        gaps = _id_gaps(prof, selected_regime=args.selected_regime, allow_requires_review=args.allow_requires_review)
    except PermissionError as exc:
        raise ToolExecutionError("rule_requires_review", str(exc)) from None
    return {"gaps": gaps, "row_count": len(gaps), "summary": f"{len(gaps)} deduction gap(s) identified"}


async def _h_simulate_tax(_ctx: ExecutionContext, args: TaxSimInput) -> dict[str, Any]:
    prof = _resolve_tax_profile(args)
    try:
        res = _sim_scenario(prof, args.change, baseline_regime=args.baseline_regime, allow_requires_review=args.allow_requires_review)
    except PermissionError as exc:
        raise ToolExecutionError("rule_requires_review", str(exc)) from None
    return {"simulation": res.model_dump(mode="json"), "row_count": 1, "summary": f"Scenario '{res.scenario_label}': Δ tax={res.tax_delta}"}


async def _h_audit_pack(_ctx: ExecutionContext, args: TaxEligInput) -> dict[str, Any]:
    prof = _resolve_tax_profile(args)
    try:
        cmp_res = _compare_tax(prof, allow_requires_review=args.allow_requires_review)
        elig = _eval_elig(prof, selected_regime=args.selected_regime, allow_requires_review=args.allow_requires_review)
    except PermissionError as exc:
        raise ToolExecutionError("rule_requires_review", str(exc)) from None
    pack = build_tax_audit_pack_dict(profile=prof, comparison=cmp_res, eligibility=elig, reconciliation_findings=[])
    return {"audit_pack": pack, "row_count": 1, "summary": f"Tax audit pack ({prof.financial_year}) generated"}


# ── Risk & Planning Handlers ───────────────────────────────────────────────
async def _h_budgets(ctx: ExecutionContext, args: MonthInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "budgets")
    month = args.month or month_key(ctx.now)
    if ad is not None:
        items = [
            {
                **b,
                "over_budget": b.get("over_budget", Decimal(str(b.get("spent_amount", 0))) > Decimal(str(b.get("limit_amount", 0)))),
            }
            for b in ad
            if b.get("month") == month
        ]
        return {"budgets": items, "month": month, "row_count": len(items), "summary": f"{len(items)} budget(s) in {month}", "preview": {"columns": ["category", "spent", "limit"], "rows": [[b.get("category"), str(b.get("spent_amount")), str(b.get("limit_amount"))] for b in items[:5]]}}
    from backend.database import Budget, get_sessionmaker, spent_subquery

    start, end = month_bounds(month)
    async with get_sessionmaker()() as session:
        rows = (await session.execute(select(Budget.category, Budget.month, Budget.limit_amount, spent_subquery(start, end).label("spent")).where(Budget.user_id == ctx.user_id, Budget.month == month))).all()
    items = [{"category": r.category, "month": r.month, "limit_amount": str(r.limit_amount), "spent_amount": str(r.spent), "over_budget": r.spent > r.limit_amount} for r in rows]
    return {"budgets": items, "month": month, "row_count": len(items), "summary": f"{len(items)} budget(s) in {month}"}


async def _h_forecast(ctx: ExecutionContext, _args: EmptyInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "forecast")
    if ad is not None:
        return ad
    raise ToolExecutionError("dependency_unavailable", "Forecast cache requires live Redis and Celery AutoARIMA worker.")


async def _h_anomalies(ctx: ExecutionContext, _args: EmptyInput) -> dict[str, Any]:
    ad = _require_db_or_adapter(ctx, "anomalies")
    if ad is not None:
        return ad
    raise ToolExecutionError("dependency_unavailable", "Nightly anomaly scores require live PostgreSQL.")


async def _h_financial_summary(ctx: ExecutionContext, args: MonthInput) -> dict[str, Any]:
    cf = await _h_income_expense_summary(ctx, args)
    bud = await _h_budgets(ctx, args)
    flg = await _h_find_flagged(ctx, CategoryLimitInput(limit=5))
    return {
        "cashflow": cf, "budgets": bud, "flagged": flg, "row_count": 3,
        "summary": f"Summary for {cf['month']}: {cf['summary']} · {bud['row_count']} budget(s) · {flg['row_count']} flagged",
        "citations": cf.get("citations", []),
    }


def build_default_registry() -> ToolRegistry:
    reg = ToolRegistry()
    # Transaction tools
    reg.register(ToolSpec("query_transactions", "transactions", "List user transactions filtered by category/month.", CategoryLimitInput, _h_query_transactions))
    reg.register(ToolSpec("get_transaction_details", "transactions", "Get full details and fraud factors for one transaction.", TxIdInput, _h_get_tx_details))
    reg.register(ToolSpec("search_transactions", "transactions", "Find transactions semantically or by keyword.", SearchQueryInput, _h_search_transactions))
    reg.register(ToolSpec("aggregate_spending", "transactions", "Exact spending totals by month and optional category.", CategoryLimitInput, _h_aggregate_spending))
    reg.register(ToolSpec("compare_spending_periods", "transactions", "Compare exact spending and category deltas between two YYYY-MM months.", PeriodCompareInput, _h_compare_periods))
    reg.register(ToolSpec("get_top_merchants", "transactions", "Rank top expense merchants for a month.", CategoryLimitInput, _h_top_merchants))
    reg.register(ToolSpec("get_income_expense_summary", "transactions", "Exact monthly income, expense, and net cashflow.", MonthInput, _h_income_expense_summary))
    reg.register(ToolSpec("find_flagged_transactions", "transactions", "Return high-risk or flagged transactions.", CategoryLimitInput, _h_find_flagged))
    reg.register(ToolSpec(
        "run_sql_query",
        "transactions",
        (
            "Run ONE validated read-only SELECT against "
            "agent_transactions(id, occurred_at, occurred_date, amount, category, "
            "transaction_type ['income'|'expense'], description, merchant, is_flagged, "
            "risk_level, fraud_score, source) or agent_budgets(category, month, limit_amount). "
            "Always filter transaction_type='expense' for spending queries and include merchant/description when listing rows."
        ),
        SqlInput,
        _h_run_sql,
        retryable=True,
    ))
    # Document & profile tools
    reg.register(ToolSpec("list_financial_documents", "documents", "List user documents in the encrypted vault.", DocListInput, _h_list_docs))
    reg.register(ToolSpec("search_document_evidence", "documents", "Search latest active user document chunks with page citations.", DocSearchInput, _h_search_doc_evidence))
    reg.register(ToolSpec("get_extracted_financial_facts", "documents", "Get structured extracted facts and confirmation status for a financial year.", FyInput, _h_get_doc_facts))
    reg.register(ToolSpec("get_document_reconciliation_findings", "documents", "Get open Form 16/26AS/AIS and statement reconciliation findings.", FyInput, _h_get_reconciliation))
    reg.register(ToolSpec("get_financial_profile", "profile", "Build canonical evidence-grounded financial profile with conflicts and completeness.", FyInput, _h_get_profile))
    # Tax & public KB tools (pure deterministic, public/derived — no DB outage risk)
    reg.register(ToolSpec("get_supported_tax_periods", "tax", "List supported/historical/requires_review FY tax periods and capability matrix.", EmptyInput, _h_supported_periods, sensitivity="public"))
    reg.register(ToolSpec("search_tax_knowledge", "tax", "Search reviewed public Indian tax knowledge with FY & legislation filters.", KbSearchInput, _h_search_kb, sensitivity="public"))
    reg.register(ToolSpec("get_tax_rule_evidence", "tax", "Fetch a single public tax knowledge entry by doc_id with checksum.", KbDocInput, _h_get_kb_entry, sensitivity="public"))
    reg.register(ToolSpec("calculate_tax", "tax", "Run deterministic Decimal tax calculation for one regime.", TaxCalcInput, _h_calc_tax, sensitivity="internal"))
    reg.register(ToolSpec("compare_tax_regimes", "tax", "Compare New vs Old Regime on identical facts and FY.", TaxCmpInput, _h_compare_tax, sensitivity="internal"))
    reg.register(ToolSpec("evaluate_deduction_eligibility", "tax", "Evaluate 6-state deduction eligibility with legal citations.", TaxEligInput, _h_eligibility, sensitivity="internal"))
    reg.register(ToolSpec("identify_deduction_gaps", "tax", "Identify unused deduction headroom and missing evidence.", TaxEligInput, _h_deduction_gaps, sensitivity="internal"))
    reg.register(ToolSpec("simulate_tax_scenario", "tax", "Run isolated what-if tax simulation (never mutates profile).", TaxSimInput, _h_simulate_tax, sensitivity="internal"))
    reg.register(ToolSpec("generate_tax_audit_pack", "tax", "Generate auditable tax report JSON (not an official return).", TaxEligInput, _h_audit_pack, sensitivity="internal"))
    # Risk, planning & reporting
    reg.register(ToolSpec("get_transaction_risk", "risk", "Get fraud score and risk level for one transaction.", TxIdInput, _h_get_tx_details))
    reg.register(ToolSpec("explain_transaction_risk", "risk", "Get TreeSHAP risk factors for one transaction.", TxIdInput, _h_get_tx_details))
    reg.register(ToolSpec("get_recent_fraud_alerts", "risk", "Get recent flagged fraud alerts.", CategoryLimitInput, _h_find_flagged))
    reg.register(ToolSpec("get_spending_anomalies", "risk", "Get precomputed spending anomaly report.", EmptyInput, _h_anomalies))
    reg.register(ToolSpec("get_budget_status", "planning", "Get monthly category budget limits and live spent amounts.", MonthInput, _h_budgets))
    reg.register(ToolSpec("get_spending_forecast", "planning", "Get 4-week AutoARIMA spending forecast from cache.", EmptyInput, _h_forecast))
    reg.register(ToolSpec("get_cashflow_summary", "planning", "Get monthly income, expense, and net cashflow summary.", MonthInput, _h_income_expense_summary))
    reg.register(ToolSpec("generate_financial_summary", "reporting", "Generate evidence-backed monthly financial summary.", MonthInput, _h_financial_summary))

    # ── Phase 5: Financial Planning, Scenarios & Proactive Intelligence ──
    from backend.financial.planning.cashflow import compute_financial_position
    from backend.financial.planning.emergency_fund import compute_emergency_reserve
    from backend.financial.planning.goals import evaluate_goal_portfolio
    from backend.financial.planning.insights import generate_proactive_insights
    from backend.financial.planning.loans import compare_debt_strategies, generate_loan_schedule
    from backend.financial.planning.models import FinancialPositionSnapshot, GoalInput, LoanInput, PlanningScenarioChange
    from backend.financial.planning.projections import project_cashflow
    from backend.financial.planning.recurring import detect_recurring_patterns
    from backend.financial.planning.scenarios import evaluate_planning_scenario
    from datetime import date as _date

    class ReserveToolInput(BaseModel):
        model_config = ConfigDict(extra="forbid")
        liquid_cash_reserve: Decimal | None = Field(default=None, ge=Decimal("0"))
        monthly_essential_expense: Decimal | None = Field(default=None, ge=Decimal("0"))
        target_months: int = Field(default=6, ge=1, le=36)

    class DebtCompareToolInput(BaseModel):
        model_config = ConfigDict(extra="forbid")
        loans: list[LoanInput] = Field(min_length=1, max_length=10)
        extra_monthly_budget: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))

    class PlanScenarioToolInput(BaseModel):
        model_config = ConfigDict(extra="forbid")
        baseline: FinancialPositionSnapshot
        change: PlanningScenarioChange

    class GoalsToolInput(BaseModel):
        model_config = ConfigDict(extra="forbid")
        goals: list[GoalInput] = Field(default_factory=list, max_length=20)
        available_monthly_surplus: Decimal | None = None
        liquid_cash_reserve: Decimal | None = Field(default=None, ge=Decimal("0"))

    async def _h_fin_position(ctx: ExecutionContext, args: MonthInput) -> dict[str, Any]:
        ad = _require_db_or_adapter(ctx, "transactions")
        month = args.month or month_key(ctx.now)
        txs = ad if ad is not None else []
        if ad is None:
            from backend.database import Transaction, get_sessionmaker
            async with get_sessionmaker()() as s:
                rows = (await s.execute(select(Transaction).where(Transaction.user_id == ctx.user_id).limit(500))).scalars().all()
            txs = [{"id": str(r.id), "description": r.description, "merchant": r.merchant, "category": r.category, "amount": str(r.amount), "transaction_type": r.transaction_type, "occurred_at": r.occurred_at.isoformat()} for r in rows]
        snap = compute_financial_position(transactions=txs, as_of_date=ctx.now.date(), month_prefix=month)
        return {"position": snap.model_dump(mode="json"), "row_count": 1, "summary": f"Position ({month}): surplus={snap.monthly_surplus}, reserve={snap.liquid_cash_reserve.value}"}

    async def _h_emergency_reserve(_ctx: ExecutionContext, args: ReserveToolInput) -> dict[str, Any]:
        res = compute_emergency_reserve(liquid_cash_reserve=args.liquid_cash_reserve, monthly_essential_expense=args.monthly_essential_expense, target_months=args.target_months)
        return {"reserve": res.model_dump(mode="json"), "row_count": 1, "summary": f"Emergency reserve: {res.months_covered} mo ({res.status})"}

    async def _h_loan_sched(_ctx: ExecutionContext, args: LoanInput) -> dict[str, Any]:
        res = generate_loan_schedule(args, include_rows=False)
        return {"loan": res.model_dump(mode="json"), "row_count": 1, "summary": f"EMI ₹{res.monthly_emi:,.2f}, total interest ₹{res.total_interest:,.2f}, payoff {res.actual_months_to_payoff} mo"}

    async def _h_debt_cmp(_ctx: ExecutionContext, args: DebtCompareToolInput) -> dict[str, Any]:
        res = compare_debt_strategies(args.loans, args.extra_monthly_budget)
        return {"comparison": res, "row_count": len(args.loans), "summary": f"Avalanche saves ₹{res.get('interest_saved_avalanche_vs_snowball', '0')} vs Snowball"}

    async def _h_plan_sim(_ctx: ExecutionContext, args: PlanScenarioToolInput) -> dict[str, Any]:
        res = evaluate_planning_scenario(args.baseline, args.change)
        return {"scenario": res.model_dump(mode="json"), "row_count": 1, "summary": f"Scenario '{res.label}': {res.affordability_signal}, Δ/mo={res.monthly_surplus_delta}"}

    async def _h_recurring(ctx: ExecutionContext, _args: EmptyInput) -> dict[str, Any]:
        ad = _require_db_or_adapter(ctx, "transactions")
        txs = ad if ad is not None else []
        if ad is None:
            from backend.database import Transaction, get_sessionmaker
            async with get_sessionmaker()() as s:
                rows = (await s.execute(select(Transaction).where(Transaction.user_id == ctx.user_id).limit(500))).scalars().all()
            txs = [{"id": str(r.id), "description": r.description, "merchant": r.merchant, "category": r.category, "amount": str(r.amount), "transaction_type": r.transaction_type, "occurred_at": r.occurred_at.isoformat()} for r in rows]
        pats = detect_recurring_patterns(txs, as_of_date=ctx.now.date())
        return {"patterns": [p.model_dump(mode="json") for p in pats], "row_count": len(pats), "summary": f"{len(pats)} recurring pattern(s) detected"}

    async def _h_proj_cf(ctx: ExecutionContext, _args: EmptyInput) -> dict[str, Any]:
        rec = await _h_recurring(ctx, EmptyInput())
        from backend.financial.planning.models import RecurringPattern as _RP
        pats = [_RP.model_validate(p) for p in rec["patterns"]]
        proj = project_cashflow(opening_balance=None, recurring_patterns=pats)
        return {"projection": proj, "row_count": len(proj["points"]), "summary": "30/90/180-day deterministic net cashflow projection"}

    async def _h_goals_eval(ctx: ExecutionContext, args: GoalsToolInput) -> dict[str, Any]:
        out = evaluate_goal_portfolio(args.goals, as_of_date=ctx.now.date(), available_monthly_surplus=args.available_monthly_surplus, liquid_cash_reserve=args.liquid_cash_reserve)
        return {"portfolio": out, "row_count": len(args.goals), "summary": f"Evaluated {len(args.goals)} goal(s)"}

    async def _h_get_goals(ctx: ExecutionContext, _args: EmptyInput) -> dict[str, Any]:
        ad = _require_db_or_adapter(ctx, "goals")
        if ad is not None:
            return {"goals": ad, "row_count": len(ad), "summary": f"{len(ad)} goal(s)"}
        raise ToolExecutionError("dependency_unavailable", "Saved goals require live PostgreSQL.")

    async def _h_insights(ctx: ExecutionContext, args: MonthInput) -> dict[str, Any]:
        pos_out = await _h_fin_position(ctx, args)
        rec_out = await _h_recurring(ctx, EmptyInput())
        from backend.financial.planning.models import FinancialPositionSnapshot as _FPS, RecurringPattern as _RP
        pos = _FPS.model_validate(pos_out["position"])
        pats = [_RP.model_validate(p) for p in rec_out["patterns"]]
        res = compute_emergency_reserve(liquid_cash_reserve=pos.liquid_cash_reserve.value, monthly_essential_expense=pos.monthly_essential_expense.value)
        items = generate_proactive_insights(position=pos, emergency_reserve=res, recurring_patterns=pats, budgets=ctx.adapters.get("budgets"), transactions=ctx.adapters.get("transactions"), reconciliation_findings=ctx.adapters.get("reconciliation"))
        return {"insights": [i.model_dump(mode="json") for i in items], "row_count": len(items), "summary": f"{len(items)} proactive insight(s)"}

    async def _h_explain_insight(ctx: ExecutionContext, args: MonthInput) -> dict[str, Any]:
        return await _h_insights(ctx, args)

    reg.register(ToolSpec("get_financial_position", "planning", "Compute canonical financial position with provenance, transfers excluded & refunds netted.", MonthInput, _h_fin_position))
    reg.register(ToolSpec("get_emergency_reserve_status", "planning", "Compute emergency fund coverage & runway months deterministically.", ReserveToolInput, _h_emergency_reserve, sensitivity="internal"))
    reg.register(ToolSpec("calculate_loan_schedule", "planning", "Compute fixed-rate EMI, total interest, and prepayment savings.", LoanInput, _h_loan_sched, sensitivity="internal"))
    reg.register(ToolSpec("compare_loan_scenarios", "planning", "Compare Avalanche vs Snowball debt payoff strategies.", DebtCompareToolInput, _h_debt_cmp, sensitivity="internal"))
    reg.register(ToolSpec("simulate_financial_scenario", "planning", "Run isolated baseline-vs-scenario evaluation (never mutates records).", PlanScenarioToolInput, _h_plan_sim, sensitivity="internal"))
    reg.register(ToolSpec("get_recurring_transactions", "planning", "Detect recurring expenses, subscriptions, and income patterns.", EmptyInput, _h_recurring))
    reg.register(ToolSpec("project_cashflow", "planning", "Project deterministic 30/90/180-day net cashflow from recurring patterns.", EmptyInput, _h_proj_cf))
    reg.register(ToolSpec("get_financial_goals", "planning", "List user-defined financial goals.", EmptyInput, _h_get_goals))
    reg.register(ToolSpec("calculate_goal_funding", "planning", "Evaluate required monthly funding and multi-goal surplus contention.", GoalsToolInput, _h_goals_eval, sensitivity="internal"))
    reg.register(ToolSpec("get_proactive_financial_insights", "planning", "Generate deduplicated proactive financial insights with evidence.", MonthInput, _h_insights))
    reg.register(ToolSpec("explain_financial_insight", "planning", "Explain active proactive financial insights and review actions.", MonthInput, _h_explain_insight))

    # Phase 6 read-only risk policy & feedback tools (NO training/promotion tools exposed!)
    async def _h_risk_policy(_ctx: ExecutionContext, _args: EmptyInput) -> dict[str, Any]:
        from ml_models.policy import RiskPolicy
        from ml_models.registry import DEFAULT_REGISTRY_PATH, LocalModelRegistry
        active = LocalModelRegistry(DEFAULT_REGISTRY_PATH).get_active()
        pol = RiskPolicy()
        return {
            "policy": pol.to_dict(),
            "active_model_version": active.model_version if active else "unknown",
            "feature_schema_version": active.feature_schema_version if active else "v1.0",
            "decision_support_only": True,
            "auto_block_enabled": False,
            "caveat": "Scores indicate statistical unusualness on synthetic training distributions — NOT confirmed fraud.",
            "row_count": 1,
            "summary": f"Risk policy {pol.policy_version} (model {active.model_version if active else 'unknown'}, advisory only, auto-block disabled)",
        }

    async def _h_feedback_status(ctx: ExecutionContext, _args: EmptyInput) -> dict[str, Any]:
        ad = _require_db_or_adapter(ctx, "risk_feedback")
        if ad is not None:
            return {"items": ad, "row_count": len(ad), "summary": f"{len(ad)} feedback record(s)"}
        from backend.database import RiskAlertFeedback, get_sessionmaker
        async with get_sessionmaker()() as s:
            rows = (
                await s.execute(
                    select(RiskAlertFeedback)
                    .where(RiskAlertFeedback.user_id == ctx.user_id)
                    .order_by(desc(RiskAlertFeedback.updated_at))
                    .limit(20)
                )
            ).scalars().all()
        items = [
            {
                "transaction_id": str(r.transaction_id),
                "model_version": r.model_version,
                "fraud_score": r.fraud_score,
                "risk_level": r.risk_level,
                "feedback_status": r.feedback_status,
                "updated_at": r.updated_at.isoformat(),
            }
            for r in rows
        ]
        return {"items": items, "row_count": len(items), "summary": f"{len(items)} risk feedback record(s)"}

    reg.register(ToolSpec("get_risk_policy_summary", "risk", "Return active advisory risk-policy version, thresholds, and active model metadata (no auto-blocking).", EmptyInput, _h_risk_policy, sensitivity="internal"))
    reg.register(ToolSpec("get_alert_feedback_status", "risk", "Return tenant-scoped user feedback statuses on flagged risk alerts.", EmptyInput, _h_feedback_status))
    return reg
