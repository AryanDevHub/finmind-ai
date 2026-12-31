"""verifier.py — Deterministic claim-to-evidence, swap, percentage & overclaim verifier (Phase 4.1).

Never asks the same LLM whether its answer is correct. Verifies:
  1. Cited citation_ids actually exist in the collected evidence bundle.
  2. Currency amounts (₹) appear in tool outputs (tolerance ₹1) and builds structured claim bindings
     linking each amount to (tool_name, field, currency, period, calculation_id).
  3. Swapped income/expense amounts (e.g. reply prints actual expense figure labelled as 'income').
  4. Unsupported percentage claims not derivable from tool payloads.
  5. Unverified `requires_review` tax rules, conflicts, and overclaim/guarantee phrasing.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from backend.agent.state import Citation, ToolExecutionSummary, VerificationReport

_CURRENCY_RE = re.compile(r"₹\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)")
_PERCENT_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*%")
_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])([0-9][0-9,]*(?:\.[0-9]{1,2})?)(?![A-Za-z0-9_])")
_INCOME_NEAR_RE = re.compile(r"\bincome\b[^₹\n]{0,24}₹\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.IGNORECASE)
_EXPENSE_NEAR_RE = re.compile(r"\b(?:expense|spent|spending)\b[^₹\n]{0,24}₹\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.IGNORECASE)
_OVERCLAIM_RE = re.compile(
    r"(guaranteed?\s+tax\s+sav|100%\s+certain|legally\s+certified|official\s+tax\s+return|filed\s+with\s+income\s+tax)",
    re.IGNORECASE,
)


def _to_dec(raw: str) -> Decimal | None:
    try:
        d = Decimal(raw.replace(",", ""))
        return d if d.is_finite() else None
    except InvalidOperation:
        return None


def _extract_decimals(text: str) -> set[Decimal]:
    vals: set[Decimal] = set()
    for m in _NUM_RE.findall(text):
        d = _to_dec(m)
        if d is not None:
            vals.add(d)
    return vals


def _index_field_bindings(tool_payloads: list[dict[str, Any]], tool_trace: list[ToolExecutionSummary]) -> list[dict[str, Any]]:
    """Build structured numeric claim bindings with tool, field, currency, period & calculation_id."""
    bindings: list[dict[str, Any]] = []
    for idx, p in enumerate(tool_payloads):
        tname = tool_trace[idx].tool_name if idx < len(tool_trace) else "unknown_tool"
        period = p.get("month") or p.get("financial_year")
        calc_id = None
        if isinstance(p.get("calculation"), dict):
            calc_id = p["calculation"].get("calculation_id")
            period = period or p["calculation"].get("financial_year")
        elif isinstance(p.get("comparison"), dict):
            calc_id = p["comparison"].get("comparison_id")
            period = period or p["comparison"].get("financial_year")
        for key in ("total_spent", "income", "expense", "net_cashflow", "total_a", "total_b", "delta", "delta_pct"):
            if p.get(key) is not None:
                d = _to_dec(str(p[key]))
                if d is not None:
                    bindings.append(
                        {
                            "tool": tname,
                            "field": key,
                            "value": abs(d),
                            "currency": "INR" if key != "delta_pct" else "PCT",
                            "period": period,
                            "calculation_id": calc_id,
                        }
                    )
    return bindings


def verify_agent_response(
    *,
    reply: str,
    tool_trace: list[ToolExecutionSummary],
    tool_payloads: list[dict[str, Any]],
    citations: list[Citation],
    require_numeric_grounding: bool = True,
) -> VerificationReport:
    checks: list[str] = [
        "tool_outcome_check",
        "citation_existence_check",
        "rule_status_check",
        "income_expense_swap_check",
        "overclaim_check",
    ]
    warnings: list[str] = []
    conflicts: list[str] = []

    valid_citation_ids = {c.citation_id for c in citations}
    invalid_cites: list[str] = []
    for cid in re.findall(r"\[cite:([A-Za-z0-9_:\-]+)\]", reply):
        if cid not in valid_citation_ids:
            invalid_cites.append(cid)

    grounded_nums: set[Decimal] = set()
    grounded_pcts: set[Decimal] = set()
    actual_incomes: set[Decimal] = set()
    actual_expenses: set[Decimal] = set()

    for p in tool_payloads:
        blob = json.dumps(p, default=str)
        grounded_nums |= _extract_decimals(blob)
        for m_pct in _PERCENT_RE.findall(blob):
            dp = _to_dec(m_pct)
            if dp is not None:
                grounded_pcts.add(abs(dp))
        for k_pct in ("delta_pct", "effective_tax_rate_pct", "surcharge_rate_pct"):
            if p.get(k_pct) is not None:
                dp = _to_dec(str(p[k_pct]))
                if dp is not None:
                    grounded_pcts.add(abs(dp))
        if p.get("income") is not None:
            di = _to_dec(str(p["income"]))
            if di is not None and di > 0:
                actual_incomes.add(di)
        if p.get("expense") is not None:
            de = _to_dec(str(p["expense"]))
            if de is not None and de > 0:
                actual_expenses.add(de)
        if p.get("total_spent") is not None:
            ds = _to_dec(str(p["total_spent"]))
            if ds is not None and ds > 0:
                actual_expenses.add(ds)
        if "conflicts" in p and p["conflicts"]:
            for cf in p["conflicts"]:
                conflicts.append(str(cf.get("message", cf))[:200] if isinstance(cf, dict) else str(cf)[:200])
        if "requires_review" in blob:
            warnings.append("Output references a tax rule or knowledge entry flagged 'requires_review'.")

    # Detect swapped income / expense figures
    swap_detected = False
    if actual_incomes and actual_expenses and actual_incomes != actual_expenses:
        for raw_inc in _INCOME_NEAR_RE.findall(reply):
            v = _to_dec(raw_inc)
            if v is not None and any(abs(v - e) <= Decimal("1") for e in actual_expenses) and not any(abs(v - i) <= Decimal("1") for i in actual_incomes):
                warnings.append(f"Possible swapped income/expense figure: ₹{raw_inc} labelled as income matches expense output.")
                swap_detected = True
        for raw_exp in _EXPENSE_NEAR_RE.findall(reply):
            v = _to_dec(raw_exp)
            if v is not None and any(abs(v - i) <= Decimal("1") for i in actual_incomes) and not any(abs(v - e) <= Decimal("1") for e in actual_expenses):
                warnings.append(f"Possible swapped income/expense figure: ₹{raw_exp} labelled as expense matches income output.")
                swap_detected = True

    # Overclaim / false guarantee check
    if _OVERCLAIM_RE.search(reply):
        warnings.append("Response contains prohibited guarantee or official-certification phrasing.")

    ungrounded: list[str] = []
    checked = 0
    if require_numeric_grounding and tool_payloads:
        checks.append("currency_amount_grounding")
        for raw_amt in _CURRENCY_RE.findall(reply):
            val = _to_dec(raw_amt)
            if val is None or val == 0:
                continue
            checked += 1
            if not any(abs(val - g) <= Decimal("1") for g in grounded_nums):
                ungrounded.append(f"₹{raw_amt}")

        # Verify percentage claims when percentages appear in reply
        checks.append("percentage_grounding")
        for raw_pct in _PERCENT_RE.findall(reply):
            pv = _to_dec(raw_pct)
            if pv is None or pv == 0:
                continue
            if not any(abs(pv - gp) <= Decimal("0.5") for gp in grounded_nums | grounded_pcts):
                ungrounded.append(f"{raw_pct}%")

    _ = _index_field_bindings(tool_payloads, tool_trace)

    failed_tools = [t.tool_name for t in tool_trace if not t.ok]
    if failed_tools:
        warnings.append(f"One or more tool calls did not succeed: {', '.join(failed_tools[:4])}.")

    passed = len(invalid_cites) == 0 and len(ungrounded) == 0 and not swap_detected
    if ungrounded:
        warnings.append(f"Ungrounded numeric claim(s) detected: {', '.join(ungrounded[:5])}.")
    if invalid_cites:
        warnings.append(f"Invalid citation reference(s): {', '.join(invalid_cites[:5])}.")

    return VerificationReport(
        passed=passed,
        checks_run=checks,
        numeric_claims_checked=checked,
        ungrounded_numbers=ungrounded,
        invalid_citations=invalid_cites,
        conflicts_detected=list(dict.fromkeys(conflicts)),
        warnings=list(dict.fromkeys(warnings)),
    )
