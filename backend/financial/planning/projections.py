"""projections.py — Deterministic 30/90/180-day cashflow projections without double counting."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from backend.financial.planning.models import CashflowProjectionPoint, RecurringPattern

_ZERO = Decimal("0")


def _q2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def project_cashflow(
    *,
    opening_balance: Decimal | None,
    recurring_patterns: list[RecurringPattern],
    monthly_discretionary_baseline: Decimal = _ZERO,
    monthly_goal_contributions: Decimal = _ZERO,
    horizon_days: tuple[int, ...] = (30, 90, 180),
) -> dict:
    """Project cashflow over requested horizons.

    If `opening_balance` is None, `projected_balance` remains None (never fabricated!).
    Active recurring patterns are scaled by cadence factor and separated cleanly from
    discretionary baseline to avoid double-counting.
    """
    active = [p for p in recurring_patterns if p.classification not in ("discontinued", "uncertain")]
    cadence_per_30d = {
        "weekly": Decimal("4.2857"),
        "monthly": Decimal("1"),
        "quarterly": Decimal("0.3333"),
        "annual": Decimal("0.0833"),
        "irregular": Decimal("0"),
    }
    monthly_inc = sum((p.average_amount * cadence_per_30d[p.cadence] for p in active if p.direction == "income"), _ZERO)
    monthly_rec_exp = sum((p.average_amount * cadence_per_30d[p.cadence] for p in active if p.direction == "expense"), _ZERO)

    points: list[CashflowProjectionPoint] = []
    for days in sorted(set(horizon_days)):
        factor = Decimal(days) / Decimal("30")
        inc = _q2(monthly_inc * factor)
        rec_e = _q2(monthly_rec_exp * factor)
        disc_e = _q2(monthly_discretionary_baseline * factor)
        goal_c = _q2(monthly_goal_contributions * factor)
        net = _q2(inc - rec_e - disc_e - goal_c)
        bal = _q2(opening_balance + net) if opening_balance is not None else None
        points.append(
            CashflowProjectionPoint(
                period_label=f"{days}-day",
                days_from_start=days,
                projected_income=inc,
                projected_recurring_expense=rec_e,
                projected_discretionary_expense=disc_e,
                projected_goal_contributions=goal_c,
                net_cashflow=net,
                cumulative_net_cashflow=net,
                projected_balance=bal,
            )
        )

    return {
        "projection_type": "deterministic_baseline",
        "opening_balance": str(_q2(opening_balance)) if opening_balance is not None else None,
        "monthly_recurring_income": str(_q2(monthly_inc)),
        "monthly_recurring_expense": str(_q2(monthly_rec_exp)),
        "points": [pt.model_dump(mode="json") for pt in points],
        "assumptions": [
            "Deterministic projection from recurring obligations + discretionary baseline; NOT a statistically calibrated confidence interval.",
            *(["Opening balance unknown — projected account balances omitted (net cashflow shown only)."] if opening_balance is None else []),
        ],
    }
