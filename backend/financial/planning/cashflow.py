"""cashflow.py — Pure-Decimal monthly cashflow aggregation handling transfers & refunds cleanly."""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from backend.financial.planning.models import FinancialPositionSnapshot, SourcedDecimal

ESSENTIAL_CATEGORIES = frozenset({"Bills", "Health", "Education", "Transport"})
TRANSFER_KEYWORDS = ("self transfer", "own account", "internal transfer", "sweep to", "fd sweep")
REFUND_KEYWORDS = ("refund", "reversal", "chargeback", "cashback reversal")

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _is_internal_transfer(tx: dict[str, Any]) -> bool:
    if tx.get("is_transfer"):
        return True
    desc = f"{tx.get('description', '')} {tx.get('merchant', '')}".lower()
    return any(k in desc for k in TRANSFER_KEYWORDS)


def _is_refund(tx: dict[str, Any]) -> bool:
    if tx.get("is_refund"):
        return True
    desc = str(tx.get("description", "")).lower()
    return any(k in desc for k in REFUND_KEYWORDS)


def compute_financial_position(
    *,
    transactions: list[dict[str, Any]],
    as_of_date: date,
    month_prefix: str | None = None,
    liquid_cash_reserve: Decimal | None = None,
    reserve_provenance: str = "unknown",
    monthly_emi: Decimal = _ZERO,
    outstanding_debt: Decimal | None = None,
    allocated_goal_balances: Decimal = _ZERO,
    active_goals_count: int = 0,
) -> FinancialPositionSnapshot:
    """Compute canonical financial position. Never infers bank balance from incomplete ledger."""
    inc = _ZERO
    essential = _ZERO
    discretionary = _ZERO
    refunds = _ZERO
    transfers_excluded = 0
    saw_income = False
    saw_expense = False

    for tx in transactions:
        occ = str(tx.get("occurred_at", ""))
        if month_prefix and not occ.startswith(month_prefix):
            continue
        if _is_internal_transfer(tx):
            transfers_excluded += 1
            continue
        amt = abs(Decimal(str(tx.get("amount", 0))))
        tx_type = str(tx.get("transaction_type", "expense")).lower()
        if tx_type == "income":
            if _is_refund(tx):
                refunds += amt
            else:
                inc += amt
                saw_income = True
        else:
            saw_expense = True
            if str(tx.get("category", "Other")) in ESSENTIAL_CATEGORIES:
                essential += amt
            else:
                discretionary += amt

    # Net refunds out of discretionary spend (floor at 0)
    if refunds > _ZERO:
        reduce_disc = min(discretionary, refunds)
        discretionary -= reduce_disc
        rem = refunds - reduce_disc
        if rem > _ZERO:
            essential = max(_ZERO, essential - rem)

    total_exp = essential + discretionary
    missing: list[str] = []
    assumptions: list[str] = [
        "Internal self-transfers excluded from income and consumption totals.",
        "Refunds/reversals netted against expenses rather than inflated as income.",
    ]

    if not saw_income:
        missing.append("monthly_income")
    if not saw_expense:
        missing.append("monthly_expenses")
    if liquid_cash_reserve is None:
        missing.append("liquid_cash_reserve")
        assumptions.append("Bank balance is unknown — not inferred from transaction history.")

    surplus = _q2(inc - total_exp) if (saw_income or saw_expense) else None
    savings_rate = _q2((inc - total_exp) / inc * _HUNDRED) if inc > _ZERO else None
    essential_ratio = _q2(essential / inc * _HUNDRED) if inc > _ZERO else None
    debt_ratio = _q2(monthly_emi / inc * _HUNDRED) if inc > _ZERO and monthly_emi > _ZERO else (_ZERO if inc > _ZERO else None)
    unallocated_reserve = _q2(liquid_cash_reserve - allocated_goal_balances) if liquid_cash_reserve is not None else None

    return FinancialPositionSnapshot(
        as_of_date=as_of_date,
        monthly_income=SourcedDecimal(value=_q2(inc) if saw_income else None, provenance="verified" if saw_income else "unknown"),
        monthly_essential_expense=SourcedDecimal(value=_q2(essential) if saw_expense else None, provenance="extracted" if saw_expense else "unknown"),
        monthly_discretionary_expense=SourcedDecimal(value=_q2(discretionary) if saw_expense else None, provenance="extracted" if saw_expense else "unknown"),
        monthly_total_expense=SourcedDecimal(value=_q2(total_exp) if saw_expense else None, provenance="extracted" if saw_expense else "unknown"),
        monthly_surplus=surplus,
        savings_rate_pct=savings_rate,
        essential_expense_ratio_pct=essential_ratio,
        debt_service_ratio_pct=debt_ratio,
        liquid_cash_reserve=SourcedDecimal(value=_q2(liquid_cash_reserve) if liquid_cash_reserve is not None else None, provenance=reserve_provenance if liquid_cash_reserve is not None else "unknown"),  # type: ignore[arg-type]
        total_monthly_emi=_q2(monthly_emi),
        total_outstanding_debt=_q2(outstanding_debt) if outstanding_debt is not None else None,
        total_allocated_goal_balances=_q2(allocated_goal_balances),
        unallocated_cash_reserve=unallocated_reserve,
        active_goals_count=active_goals_count,
        transfers_excluded_count=transfers_excluded,
        refunds_netted_amount=_q2(refunds),
        missing_fields=missing,
        assumptions=assumptions,
    )
