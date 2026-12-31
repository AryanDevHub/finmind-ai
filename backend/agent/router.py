"""router.py — Intent classification, FY/date resolution, clarification gating, and execution mode selection."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from backend.agent.state import ExecutionMode, IntentCategory
from backend.money import indian_financial_year

_MONTH_RE = re.compile(r"\b(20\d{2})-(0[1-9]|1[0-2])\b")
_FY_RE = re.compile(r"\b(?:FY\s*)?(20\d{2})\s*[-–/]\s*(\d{2}|\d{4})\b", re.IGNORECASE)


@dataclass
class RoutingDecision:
    mode: ExecutionMode
    intents: list[IntentCategory]
    resolved_month: str | None = None
    compare_months: tuple[str, str] | None = None
    resolved_fy: str | None = None
    needs_clarification: bool = False
    clarification_question: str | None = None
    fast_path_tool: str | None = None
    fast_path_args: dict = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


def _prev_month(dt: datetime) -> str:
    first = dt.replace(day=1)
    prev = first - timedelta(days=1)
    return f"{prev.year:04d}-{prev.month:02d}"


def resolve_relative_dates(question: str, now: datetime, tz_name: str = "Asia/Kolkata") -> tuple[str | None, tuple[str, str] | None, str | None]:
    """Return (single_month, (month_a, month_b), financial_year) using app timezone."""
    local = now.astimezone(ZoneInfo(tz_name)) if now.tzinfo else now
    q = question.lower()
    explicit_months = [f"{y}-{m}" for y, m in _MONTH_RE.findall(question)]
    single_month: str | None = None
    compare_pair: tuple[str, str] | None = None

    if len(explicit_months) >= 2:
        compare_pair = (explicit_months[0], explicit_months[1])
    elif "last month" in q and ("this month" in q or "current month" in q):
        compare_pair = (_prev_month(local), f"{local.year:04d}-{local.month:02d}")
    elif "last month" in q or "previous month" in q:
        single_month = _prev_month(local)
    elif "this month" in q or "current month" in q:
        single_month = f"{local.year:04d}-{local.month:02d}"
    elif explicit_months:
        single_month = explicit_months[0]

    fy: str | None = None
    m_fy = _FY_RE.search(question)
    if m_fy:
        y1 = int(m_fy.group(1))
        y2 = m_fy.group(2)[-2:]
        fy = f"FY {y1}-{y2}"
    elif "previous financial year" in q or "last financial year" in q or "last fy" in q:
        cur_fy = indian_financial_year(local, tz_name)
        y1 = int(cur_fy[3:7]) - 1
        fy = f"FY {y1}-{str(y1 + 1)[-2:]}"
    elif "this financial year" in q or "current financial year" in q or "this fy" in q:
        fy = indian_financial_year(local, tz_name)
    return single_month, compare_pair, fy


def classify_and_route(
    question: str,
    *,
    now: datetime,
    tz_name: str = "Asia/Kolkata",
    active_fy: str | None = None,
) -> RoutingDecision:
    q = question.lower().strip()
    intents: list[IntentCategory] = []
    reasons: list[str] = []
    month, cmp_months, fy = resolve_relative_dates(question, now, tz_name)
    resolved_fy = fy or active_fy

    # Detect intents (supports multi-intent!)
    if any(k in q for k in ("reconcil", "26as", "mismatch", "conflicting tds", "form 16 and ais", "form 16 vs")):
        intents.append("reconciliation")
    if any(k in q for k in ("form 16", "salary slip", "document", "uploaded", "pdf", "receipt", "page reference", "evidence")):
        intents.append("document_evidence" if any(x in q for x in ("extract", "salary", "tds", "fact", "page", "how much")) else "document_search")
    if any(k in q for k in ("compare regime", "compare tax regime", "tax regime", "old vs new", "new vs old", "which regime", "better regime", "regime comparison")):
        intents.append("tax_comparison")
    elif any(k in q for k in ("calculate tax", "tax liability", "how much tax", "my tax", "income tax on")):
        intents.append("tax_calculation")
    if any(k in q for k in ("80c", "80d", "80ccd", "nps", "hra", "eligible", "eligibility")) or ("deduction" in q and "standard deduction" not in q):
        intents.append("deduction_eligibility")
    if any(k in q for k in ("what if", "simulate", "scenario", "if i invest", "if my salary")):
        intents.append("scenario_analysis")
    if any(k in q for k in ("slab", "rebate", "87a", "288a", "288b", "115bac", "rule", "surcharge", "cess", "standard deduction")):
        intents.append("tax_rules")
    if any(k in q for k in ("flagged", "fraud", "suspicious", "risk factor", "anomal", "unusual transaction")):
        intents.append("fraud_investigation")
    if any(k in q for k in ("budget", "over budget", "budget status", "utilization")):
        intents.append("budget_analysis")
    if any(k in q for k in ("forecast", "next 4 weeks", "predict spend")):
        intents.append("spending_forecast")
    if any(k in q for k in ("report", "annual summary", "financial summary", "audit pack", "full summary")):
        intents.append("financial_reporting")
    if any(k in q for k in ("like netflix", "gym", "fitness", "subscriptions", "semantic", "similar to", "find transactions")):
        intents.append("transaction_search")
    if any(k in q for k in ("spend", "spent", "expense", "cash flow", "cashflow", "income", "merchant", "category", "compare spending")):
        intents.append("transaction_analysis")
    if not intents:
        if any(k in q for k in ("what is", "explain", "how does", "difference between", "meaning of")):
            intents.append("financial_education")
        else:
            intents.append("transaction_analysis")

    # Never silently guess FY when tax calculation / comparison depends on it and none is known
    tax_sensitive = any(i in intents for i in ("tax_calculation", "tax_comparison", "deduction_eligibility", "scenario_analysis"))
    if tax_sensitive and fy is None and active_fy is None and not re.search(r"\b(?:fy|20\d{2})\b", q):
        # Only ask if the user provided numbers/asks personal calc without specifying FY
        if any(k in q for k in ("calculate", "how much tax", "which regime", "old vs new", "new vs old", "compare regime")):
            return RoutingDecision(
                mode="fast_path",
                intents=["clarification_needed", *intents],
                resolved_month=month,
                compare_months=cmp_months,
                needs_clarification=True,
                clarification_question="Which financial year should I use? Tax slabs and Sec 87A rebates differ significantly between FY 2024-25 (historical), FY 2025-26 (active), and FY 2026-27 (requires_review).",
                reasons=["Tax calculation/comparison is sensitive to financial year; refusing to silently assume one."],
            )

    # Complex multi-step workflow triggers (never hijacked by fast path!)
    is_complex = (
        len(set(intents)) >= 2
        and any(i in intents for i in ("reconciliation", "document_evidence", "tax_comparison", "financial_reporting", "scenario_analysis"))
    ) or any(k in q for k in ("compare salary documents and ledger", "investigate conflicting", "and cashflow", "prepare an annual", "end-to-end", "combine"))

    if is_complex:
        return RoutingDecision(
            mode="complex_workflow",
            intents=intents,
            resolved_month=month,
            compare_months=cmp_months,
            resolved_fy=resolved_fy,
            reasons=["Multi-intent or dependent workflow requires bounded decomposition and parallel read execution."],
        )

    # Guarded FAST PATH: strictly unambiguous, single-intent deterministic lookups — NEVER hijack complex/contextual prompts!
    _CONTEXTUAL_RE = re.compile(
        r"\b(it|that|this one|previous result|other regime|instead|except|unless|also|and then|combine|because|why|how come|explain why|should i|better)\b"
    )
    q_no_simple_and = re.sub(
        r"(income and expense|last month and this month|this month and last month|20\d{2}-\d{2} and 20\d{2}-\d{2})",
        "",
        q,
    )
    has_complex_modifier = bool(_CONTEXTUAL_RE.search(q)) or q.count("?") >= 2 or " and " in q_no_simple_and
    if len(intents) == 1 and not has_complex_modifier:
        intent = intents[0]
        if intent == "transaction_analysis" and cmp_months:
            return RoutingDecision(
                mode="fast_path", intents=intents, compare_months=cmp_months, resolved_fy=resolved_fy,
                fast_path_tool="compare_spending_periods",
                fast_path_args={"month_a": cmp_months[0], "month_b": cmp_months[1]},
                reasons=["Simple two-month period comparison."],
            )
        if intent == "transaction_analysis" and any(k in q for k in ("total spend", "how much did i spend", "total expense", "expenses this month", "expenses last month", "spending this month", "spending last month")):
            cat = None
            for c in ("Food", "Transport", "Shopping", "Entertainment", "Bills", "Health", "Education", "Investment", "Other"):
                if c.lower() in q:
                    cat = c
                    break
            args = {"month": month} if month else {}
            if cat:
                args["category"] = cat
            return RoutingDecision(
                mode="fast_path", intents=intents, resolved_month=month, resolved_fy=resolved_fy,
                fast_path_tool="aggregate_spending", fast_path_args=args,
                reasons=["Exact single-step spending aggregation."],
            )
        if intent == "transaction_analysis" and any(k in q for k in ("cash flow", "cashflow", "income vs expense", "income and expense")):
            return RoutingDecision(
                mode="fast_path", intents=intents, resolved_month=month, resolved_fy=resolved_fy,
                fast_path_tool="get_income_expense_summary", fast_path_args={"month": month} if month else {},
                reasons=["Exact monthly cashflow summary."],
            )
        if intent == "transaction_analysis" and "top merchant" in q:
            return RoutingDecision(
                mode="fast_path", intents=intents, resolved_month=month, resolved_fy=resolved_fy,
                fast_path_tool="get_top_merchants", fast_path_args={"month": month, "limit": 5} if month else {"limit": 5},
                reasons=["Exact top-merchant ranking."],
            )
        if intent == "budget_analysis":
            return RoutingDecision(
                mode="fast_path", intents=intents, resolved_month=month, resolved_fy=resolved_fy,
                fast_path_tool="get_budget_status", fast_path_args={"month": month} if month else {},
                reasons=["Direct deterministic budget lookup."],
            )
        if intent == "fraud_investigation" and any(k in q for k in ("flagged", "how many flag", "fraud alert", "recent alert")):
            return RoutingDecision(
                mode="fast_path", intents=intents, resolved_month=month, resolved_fy=resolved_fy,
                fast_path_tool="find_flagged_transactions", fast_path_args={"limit": 10},
                reasons=["Direct flagged-transaction lookup."],
            )
        if intent == "tax_rules":
            return RoutingDecision(
                mode="fast_path", intents=intents, resolved_fy=resolved_fy,
                fast_path_tool="search_tax_knowledge",
                fast_path_args={"query": question, "financial_year": resolved_fy, "include_unverified": resolved_fy == "FY 2026-27"},
                reasons=["Public reviewed tax knowledge lookup (zero LLM call required)."],
            )
        if intent == "financial_reporting" and "summary" in q and "tax" not in q:
            return RoutingDecision(
                mode="fast_path", intents=intents, resolved_month=month, resolved_fy=resolved_fy,
                fast_path_tool="generate_financial_summary", fast_path_args={"month": month} if month else {},
                reasons=["Deterministic monthly financial summary."],
            )

    return RoutingDecision(
        mode="standard",
        intents=intents,
        resolved_month=month,
        compare_months=cmp_months,
        resolved_fy=resolved_fy,
        reasons=["Standard bounded LLM tool-calling path."],
    )


async def classify_intent_with_provider(
    question: str,
    provider: Any,
    *,
    now: datetime,
    tz_name: str = "Asia/Kolkata",
    active_fy: str | None = None,
) -> RoutingDecision:
    """Optional structured model-assisted routing when deterministic routing is uncertain."""
    base = classify_and_route(question, now=now, tz_name=tz_name, active_fy=active_fy)
    if base.mode != "standard" or provider is None:
        return base
    prompt = [
        {
            "role": "system",
            "content": (
                "Classify this financial query into JSON: "
                '{"mode":"fast_path|standard|complex_workflow","intents":["..."],"needs_clarification":false}. '
                "Return JSON only."
            ),
        },
        {"role": "user", "content": question},
    ]
    try:
        import json

        resp = await provider.chat(prompt, None, timeout=10.0)
        parsed = json.loads((resp.content or "{}").strip())
        if isinstance(parsed, dict) and parsed.get("mode") in ("standard", "complex_workflow"):
            return RoutingDecision(
                mode=parsed["mode"],
                intents=base.intents,
                resolved_month=base.resolved_month,
                compare_months=base.compare_months,
                resolved_fy=base.resolved_fy,
                needs_clarification=bool(parsed.get("needs_clarification", False)),
                reasons=[*base.reasons, "Model-assisted structured routing confirmation."],
            )
    except Exception:
        pass
    return base
