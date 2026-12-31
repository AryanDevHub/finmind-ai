"""insights.py — Deterministic proactive financial insight engine with SHA-256 deduplication & cooldown."""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from backend.financial.planning.models import (
    EmergencyReserveResult,
    FinancialInsightItem,
    FinancialPositionSnapshot,
    GoalEvaluation,
    RecurringPattern,
)

_ZERO = Decimal("0")


def _fp(event_type: str, scope: str, period: str) -> str:
    return "ins_" + hashlib.sha256(f"{event_type}:{scope}:{period}".encode("utf-8")).hexdigest()[:16]


def generate_proactive_insights(
    *,
    position: FinancialPositionSnapshot,
    emergency_reserve: EmergencyReserveResult | None = None,
    budgets: list[dict[str, Any]] | None = None,
    recurring_patterns: list[RecurringPattern] | None = None,
    goal_evaluations: list[GoalEvaluation] | None = None,
    reconciliation_findings: list[dict[str, Any]] | None = None,
    transactions: list[dict[str, Any]] | None = None,
    period_label: str | None = None,
    existing_fingerprints: dict[str, tuple[str, datetime]] | None = None,
    cooldown_hours: int = 72,
    now: datetime | None = None,
) -> list[FinancialInsightItem]:
    """Generate evidence-supported, deduplicated proactive financial insights (no background LLM needed)."""
    ts = now or datetime.now(timezone.utc)
    period = period_label or position.as_of_date.strftime("%Y-%m")
    items: list[FinancialInsightItem] = []

    def _add(event_type: str, scope: str, severity: str, title: str, explanation: str, action: str, impact: Decimal | None = None, evidence: list[str] | None = None) -> None:
        fp = _fp(event_type, scope, period)
        # Deduplicate unchanged / snoozed / dismissed insights within cooldown window
        if existing_fingerprints and fp in existing_fingerprints:
            st, prev_ts = existing_fingerprints[fp]
            if st in ("dismissed", "snoozed", "open") and (ts - prev_ts) < timedelta(hours=cooldown_hours):
                return
        items.append(
            FinancialInsightItem(
                fingerprint=fp, event_type=event_type, severity=severity,  # type: ignore[arg-type]
                detected_at=ts, period_label=period, impact_amount=impact,
                title=title, explanation=explanation, suggested_action=action,
                evidence_ids=evidence or [],
            )
        )

    # 1. Negative monthly cashflow deficit
    if position.monthly_surplus is not None and position.monthly_surplus < _ZERO:
        _add(
            "cashflow_deficit", "monthly", "high",
            "Monthly Cashflow Deficit",
            f"Expenses exceeded income by ₹{abs(position.monthly_surplus):,.2f} in {period}.",
            "Review discretionary categories and upcoming obligations in the Planning Workspace.",
            impact=abs(position.monthly_surplus),
        )

    # 2. Budget overruns
    for b in budgets or []:
        spent = Decimal(str(b.get("spent_amount", 0)))
        limit = Decimal(str(b.get("limit_amount", 0)))
        if limit > _ZERO and spent > limit:
            over = spent - limit
            cat = str(b.get("category", "General"))
            _add(
                "budget_overrun", cat.lower(), "warning" if over < limit * Decimal("0.25") else "high",
                f"{cat} Budget Exceeded",
                f"Spent ₹{spent:,.2f} against ₹{limit:,.2f} limit (+₹{over:,.2f}).",
                f"Inspect {cat} transactions or adjust your {period} budget allocation.",
                impact=over,
            )

    # 3. Low / critical emergency reserve
    if emergency_reserve and emergency_reserve.status in ("low", "critical"):
        _add(
            "insufficient_emergency_reserve", "reserve", "high" if emergency_reserve.status == "critical" else "warning",
            f"Emergency Reserve {emergency_reserve.status.title()}",
            f"Liquid reserve covers {emergency_reserve.months_covered} month(s) of essential expenses (target: {emergency_reserve.target_months} months).",
            "Consider prioritizing reserve funding before discretionary commitments.",
            impact=abs(emergency_reserve.shortfall_or_surplus) if emergency_reserve.shortfall_or_surplus else None,
        )

    # 4. Recurring charge increases
    for p in recurring_patterns or []:
        if p.amount_increased_pct is not None and p.amount_increased_pct >= Decimal("10"):
            _add(
                "recurring_charge_increase", p.pattern_id, "warning",
                f"Recurring Charge Increased: {p.merchant_normalized.title()}",
                f"Latest charge increased by {p.amount_increased_pct}% vs prior average (avg ₹{p.average_amount:,.2f}).",
                "Confirm whether this price change was expected or cancel unused subscriptions.",
                evidence=p.sample_transaction_ids,
            )

    # 5. Goals falling behind schedule
    for g in goal_evaluations or []:
        if g.status == "behind_schedule" and g.monthly_gap is not None:
            _add(
                "goal_behind_schedule", g.goal_id or g.title.lower(), "warning",
                f"Goal Behind Schedule: {g.title}",
                f"Current monthly plan is ₹{g.monthly_gap:,.2f}/month below required funding to hit target date.",
                "Increase contribution, adjust target date, or rebalance goal priorities.",
                impact=g.monthly_gap,
            )

    # 6. Conflicting TDS / document reconciliation findings
    for rf in reconciliation_findings or []:
        diff = Decimal(str(rf["computed_difference"])) if rf.get("computed_difference") is not None else None
        _add(
            "tds_or_doc_conflict", str(rf.get("id", rf.get("finding_type", "recon"))),
            "high" if rf.get("severity") in ("high", "critical") else "warning",
            f"Reconciliation Finding: {str(rf.get('finding_type', '')).replace('_', ' ').title()}",
            str(rf.get("explanation", "Document discrepancy detected.")),
            "Open the Document Vault to verify supporting evidence before tax calculation.",
            impact=diff,
        )

    # 7. Potential duplicate transactions (same day, same merchant/desc, exact same amount)
    seen_tx: dict[tuple[str, str, str], str] = {}
    for tx in transactions or []:
        if tx.get("is_transfer") or tx.get("is_refund"):
            continue
        dt_s = str(tx.get("occurred_at", ""))[:10]
        key = (dt_s, str(tx.get("merchant") or tx.get("description", "")).lower().strip(), str(tx.get("amount", "")))
        tid = str(tx.get("id", ""))
        if key[1] and key in seen_tx:
            _add(
                "duplicate_transaction", f"{key[1]}:{key[0]}:{key[2]}", "warning",
                f"Possible Duplicate Charge: {key[1].title()}",
                f"Two identical charges of ₹{Decimal(str(tx.get('amount', 0))):,.2f} on {dt_s}.",
                "Verify with your bank statement whether one payment should be disputed/refunded.",
                impact=Decimal(str(tx.get("amount", 0))),
                evidence=[seen_tx[key], tid],
            )
        else:
            seen_tx[key] = tid

    # 8. Missing essential data
    if "liquid_cash_reserve" in position.missing_fields:
        _add(
            "missing_liquid_reserve", "profile", "info",
            "Liquid Cash Reserve Unknown",
            "Emergency runway and projected account balances require a verified or user-entered cash balance.",
            "Enter your liquid reserve balance in the Planning Workspace.",
        )

    return items
