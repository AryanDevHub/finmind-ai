"""scenarios.py — Isolated baseline-vs-scenario financial evaluator (never mutates records)."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from backend.financial.planning.models import (
    FinancialPositionSnapshot,
    PlanningScenarioChange,
    PlanningScenarioResult,
)

_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")


def _q2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def evaluate_planning_scenario(
    baseline: FinancialPositionSnapshot,
    change: PlanningScenarioChange,
) -> PlanningScenarioResult:
    missing: list[str] = []
    assumptions: list[str] = ["Hypothetical simulation — does NOT modify real financial records or guarantee outcomes."]
    risks: list[str] = []

    base_inc = baseline.monthly_income.value
    base_exp = baseline.monthly_total_expense.value
    base_ess = baseline.monthly_essential_expense.value
    base_res = baseline.liquid_cash_reserve.value

    if base_inc is None:
        missing.append("monthly_income")
    if base_exp is None:
        missing.append("monthly_total_expense")
    if base_res is None:
        missing.append("liquid_cash_reserve")

    if base_inc is None or base_exp is None:
        return PlanningScenarioResult(
            label=change.label, horizon_months=change.horizon_months,
            baseline_monthly_surplus=None, scenario_monthly_surplus=None,
            monthly_surplus_delta=None, baseline_cumulative_surplus=None,
            scenario_cumulative_surplus=None, cumulative_impact=None,
            inflation_adjusted_cumulative=None, reserve_months_after_purchase=None,
            affordability_signal="unknown", assumptions=assumptions, missing_inputs=missing,
            risks=["Cannot evaluate scenario without known baseline monthly income and expenses."],
            mutates_records=False,
        )

    base_surplus = _q2(base_inc - base_exp)
    scen_inc = max(_ZERO, base_inc * (_ONE + change.salary_pct_change / _HUNDRED) + change.salary_delta_monthly)
    scen_exp = max(
        _ZERO,
        base_exp + change.new_monthly_emi + change.recurring_investment_delta - change.expense_reduction_monthly - change.tax_saving_monthly_effect,
    )
    scen_surplus = _q2(scen_inc - scen_exp)
    surplus_delta = _q2(scen_surplus - base_surplus)

    if change.salary_pct_change != _ZERO or change.salary_delta_monthly != _ZERO:
        assumptions.append(f"Adjusted monthly income: ₹{base_inc:,.2f} → ₹{scen_inc:,.2f}.")
    if change.new_monthly_emi > _ZERO:
        assumptions.append(f"Added hypothetical fixed monthly EMI of ₹{change.new_monthly_emi:,.2f}.")
    if change.one_time_purchase > _ZERO:
        assumptions.append(f"Subtracted one-time purchase of ₹{change.one_time_purchase:,.2f} from cumulative cashflow/reserve.")
    if change.income_interruption_months > 0:
        assumptions.append(f"Simulated {change.income_interruption_months} month(s) with ₹0 income.")
        risks.append("Prolonged income interruption significantly compresses liquid reserves.")
    if change.recurring_investment_delta > _ZERO:
        assumptions.append("Additional recurring investment treated as cash commitment; future investment returns are NOT assumed or guaranteed.")

    h = change.horizon_months
    interrupt = min(change.income_interruption_months, h)
    base_cum = _q2(base_surplus * Decimal(h))
    # During interrupted months, scenario income drops to 0 while scenario expenses continue
    scen_cum = _q2((scen_surplus * Decimal(h - interrupt)) - (scen_exp * Decimal(interrupt)) - change.one_time_purchase)
    cum_impact = _q2(scen_cum - base_cum)

    infl_adj: Decimal | None = None
    if change.annual_inflation_pct > _ZERO:
        years = Decimal(h) / Decimal("12")
        deflator = (_ONE + change.annual_inflation_pct / _HUNDRED) ** years
        infl_adj = _q2(scen_cum / deflator)
        assumptions.append(f"Inflation-adjusted cumulative figure uses {change.annual_inflation_pct}%/yr compounding.")

    reserve_after: Decimal | None = None
    if base_res is not None and base_ess is not None and base_ess > _ZERO:
        new_res = max(_ZERO, base_res - change.one_time_purchase)
        new_ess = base_ess + change.new_monthly_emi
        reserve_after = _q2(new_res / new_ess) if new_ess > _ZERO else None
        if reserve_after is not None and reserve_after < Decimal("3"):
            risks.append(f"Reserve coverage drops to {reserve_after} month(s) — below a typical 3-month floor.")

    if scen_surplus < _ZERO or scen_cum < _ZERO:
        signal = "deficit"
        risks.append("Projected monthly or cumulative cashflow turns negative under this scenario.")
    elif (
        interrupt == 0
        and base_inc > _ZERO
        and (scen_surplus / base_inc) >= Decimal("0.15")
        and (reserve_after is None or reserve_after >= Decimal("3"))
    ):
        signal = "comfortable"
    else:
        signal = "tight"

    return PlanningScenarioResult(
        label=change.label,
        horizon_months=h,
        baseline_monthly_surplus=base_surplus,
        scenario_monthly_surplus=scen_surplus,
        monthly_surplus_delta=surplus_delta,
        baseline_cumulative_surplus=base_cum,
        scenario_cumulative_surplus=scen_cum,
        cumulative_impact=cum_impact,
        inflation_adjusted_cumulative=infl_adj,
        reserve_months_after_purchase=reserve_after,
        affordability_signal=signal,  # type: ignore[arg-type]
        assumptions=assumptions,
        missing_inputs=missing,
        risks=risks,
        mutates_records=False,
    )
