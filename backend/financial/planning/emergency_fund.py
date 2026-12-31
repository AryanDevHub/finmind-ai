"""emergency_fund.py — Deterministic emergency reserve coverage & runway analysis."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from backend.financial.planning.models import EmergencyReserveResult

_ZERO = Decimal("0")


def _q2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def compute_emergency_reserve(
    *,
    liquid_cash_reserve: Decimal | None,
    monthly_essential_expense: Decimal | None,
    target_months: int = 6,
) -> EmergencyReserveResult:
    if target_months < 1:
        raise ValueError("target_months must be >= 1")
    if liquid_cash_reserve is None or monthly_essential_expense is None or monthly_essential_expense <= _ZERO:
        missing = []
        if liquid_cash_reserve is None:
            missing.append("liquid_cash_reserve unknown")
        if monthly_essential_expense is None or monthly_essential_expense <= _ZERO:
            missing.append("monthly_essential_expense unknown or zero")
        return EmergencyReserveResult(
            liquid_cash_reserve=_q2(liquid_cash_reserve) if liquid_cash_reserve is not None else None,
            monthly_essential_expense=_q2(monthly_essential_expense) if monthly_essential_expense is not None else None,
            months_covered=None,
            target_months=target_months,
            target_amount=_q2(monthly_essential_expense * target_months) if (monthly_essential_expense and monthly_essential_expense > _ZERO) else None,
            shortfall_or_surplus=None,
            status="unknown",
            assumptions=[f"Cannot compute runway: {', '.join(missing)}."],
        )

    months = _q2(liquid_cash_reserve / monthly_essential_expense)
    target_amt = _q2(monthly_essential_expense * Decimal(target_months))
    diff = _q2(liquid_cash_reserve - target_amt)
    if months >= Decimal(target_months):
        st = "strong"
    elif months >= Decimal("3"):
        st = "adequate"
    elif months >= Decimal("1"):
        st = "low"
    else:
        st = "critical"

    return EmergencyReserveResult(
        liquid_cash_reserve=_q2(liquid_cash_reserve),
        monthly_essential_expense=_q2(monthly_essential_expense),
        months_covered=months,
        target_months=target_months,
        target_amount=target_amt,
        shortfall_or_surplus=diff,
        status=st,  # type: ignore[arg-type]
        assumptions=[
            f"Runway uses essential monthly expenses against stated liquid reserve (target: {target_months} months).",
            "Does not account for credit lines or non-liquid investments.",
        ],
    )
