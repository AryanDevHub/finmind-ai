"""goals.py — Deterministic goal funding calculator & multi-goal surplus contention detector."""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from backend.financial.planning.models import GoalEvaluation, GoalInput

_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_TWELVE = Decimal("12")


def _q2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + (end.month - start.month)


def evaluate_goal(goal: GoalInput, *, as_of_date: date) -> GoalEvaluation:
    remaining = _q2(max(_ZERO, goal.target_amount - goal.allocated_balance))
    assumptions: list[str] = []
    if goal.expected_annual_return_pct > _ZERO:
        assumptions.append(f"Illustrative {goal.expected_annual_return_pct}% annual compounding assumption — returns are NOT guaranteed.")
    else:
        assumptions.append("Assumes 0% return (pure principal savings).")

    if remaining <= _ZERO:
        return GoalEvaluation(
            goal_id=goal.goal_id, title=goal.title, category=goal.category,
            target_amount=_q2(goal.target_amount), allocated_balance=_q2(goal.allocated_balance),
            remaining_amount=_ZERO, months_to_target=0, required_monthly_contribution=_ZERO,
            planned_monthly_contribution=_q2(goal.planned_monthly_contribution),
            estimated_completion_months=0, monthly_gap=_ZERO, status="achieved", assumptions=assumptions,
        )

    r = goal.expected_annual_return_pct / (_HUNDRED * _TWELVE)
    months_target: int | None = None
    required_monthly: Decimal | None = None
    if goal.target_date is not None:
        m = _months_between(as_of_date, goal.target_date)
        if m <= 0:
            return GoalEvaluation(
                goal_id=goal.goal_id, title=goal.title, category=goal.category,
                target_amount=_q2(goal.target_amount), allocated_balance=_q2(goal.allocated_balance),
                remaining_amount=remaining, months_to_target=m, required_monthly_contribution=None,
                planned_monthly_contribution=_q2(goal.planned_monthly_contribution),
                estimated_completion_months=None, monthly_gap=None, status="invalid_date",
                assumptions=[*assumptions, "Target date is today or in the past."],
            )
        months_target = m
        if r == _ZERO:
            required_monthly = _q2(remaining / Decimal(m))
        else:
            fv_current = goal.allocated_balance * ((_ONE + r) ** m)
            need_fv = max(_ZERO, goal.target_amount - fv_current)
            required_monthly = _q2(need_fv * r / (((_ONE + r) ** m) - _ONE)) if need_fv > _ZERO else _ZERO

    # Simulate completion months with planned monthly contribution
    est_months: int | None = None
    if goal.planned_monthly_contribution > _ZERO or (r > _ZERO and goal.allocated_balance > _ZERO):
        bal = goal.allocated_balance
        for step in range(1, 601):
            bal = bal * (_ONE + r) + goal.planned_monthly_contribution
            if bal >= goal.target_amount:
                est_months = step
                break

    if required_monthly is not None:
        gap = _q2(required_monthly - goal.planned_monthly_contribution)
        st = "on_track" if gap <= _ZERO else "behind_schedule"
    elif goal.planned_monthly_contribution > _ZERO:
        gap = None
        st = "on_track"
    else:
        gap = None
        st = "unfunded"

    return GoalEvaluation(
        goal_id=goal.goal_id, title=goal.title, category=goal.category,
        target_amount=_q2(goal.target_amount), allocated_balance=_q2(goal.allocated_balance),
        remaining_amount=remaining, months_to_target=months_target,
        required_monthly_contribution=required_monthly,
        planned_monthly_contribution=_q2(goal.planned_monthly_contribution),
        estimated_completion_months=est_months, monthly_gap=gap, status=st,  # type: ignore[arg-type]
        assumptions=assumptions,
    )


def evaluate_goal_portfolio(
    goals: list[GoalInput],
    *,
    as_of_date: date,
    available_monthly_surplus: Decimal | None = None,
    liquid_cash_reserve: Decimal | None = None,
) -> dict[str, Any]:
    evals = [evaluate_goal(g, as_of_date=as_of_date) for g in goals]
    total_planned = sum((g.planned_monthly_contribution for g in goals), _ZERO)
    total_allocated = sum((g.allocated_balance for g in goals), _ZERO)
    surplus_exceeded = (
        total_planned > available_monthly_surplus
        if available_monthly_surplus is not None
        else None
    )
    reserve_overallocated = (
        total_allocated > liquid_cash_reserve
        if liquid_cash_reserve is not None
        else None
    )
    return {
        "goals": [e.model_dump(mode="json") for e in evals],
        "total_planned_monthly": str(_q2(total_planned)),
        "total_allocated_balance": str(_q2(total_allocated)),
        "available_monthly_surplus": str(_q2(available_monthly_surplus)) if available_monthly_surplus is not None else None,
        "surplus_exceeded": surplus_exceeded,
        "reserve_overallocated": reserve_overallocated,
        "warnings": [
            *(["Planned goal contributions exceed available monthly surplus."] if surplus_exceeded else []),
            *(["Allocated goal balances exceed known liquid cash reserve (double-allocation risk)."] if reserve_overallocated else []),
        ],
    }
