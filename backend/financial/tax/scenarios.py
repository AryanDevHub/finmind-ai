"""scenarios.py — Isolated what-if tax scenario simulator (never mutates the real profile)."""
from __future__ import annotations

from decimal import Decimal

from backend.financial.tax.calculator import calculate_tax
from backend.financial.tax.models import TaxProfileInput, TaxRegime, TaxScenarioChange, TaxScenarioResult

_ZERO = Decimal("0")


def simulate_tax_scenario(
    baseline_profile: TaxProfileInput,
    change: TaxScenarioChange,
    *,
    baseline_regime: TaxRegime = "new",
    verified_monthly_surplus: Decimal | None = None,
    allow_requires_review: bool = False,
) -> TaxScenarioResult:
    """Recompute complete tax liability under hypothetical changes on a deep copy of `baseline_profile`."""
    base_copy = baseline_profile.model_copy(deep=True)
    scen_copy = baseline_profile.model_copy(deep=True)

    assumptions: list[str] = ["Hypothetical simulation — does NOT modify your saved financial profile or documents."]
    cash_outflow = _ZERO

    if change.gross_salary_delta != _ZERO and scen_copy.gross_salary is not None:
        scen_copy.gross_salary = max(_ZERO, scen_copy.gross_salary + change.gross_salary_delta)
        assumptions.append(f"Gross salary adjusted by ₹{change.gross_salary_delta:,.0f}.")
    if change.other_income_interest_delta != _ZERO:
        cur = scen_copy.other_income_interest or _ZERO
        scen_copy.other_income_interest = max(_ZERO, cur + change.other_income_interest_delta)
        assumptions.append(f"Interest income adjusted by ₹{change.other_income_interest_delta:,.0f}.")

    if change.deduction_80c_set is not None:
        delta = max(_ZERO, change.deduction_80c_set - (scen_copy.deduction_80c or _ZERO))
        cash_outflow += delta
        scen_copy.deduction_80c = change.deduction_80c_set
        assumptions.append(f"Sec 80C set to ₹{change.deduction_80c_set:,.0f} (incremental cash commitment ₹{delta:,.0f}).")
    if change.deduction_80d_self_set is not None:
        delta = max(_ZERO, change.deduction_80d_self_set - (scen_copy.deduction_80d_self or _ZERO))
        cash_outflow += delta
        scen_copy.deduction_80d_self = change.deduction_80d_self_set
        assumptions.append(f"Sec 80D (self) set to ₹{change.deduction_80d_self_set:,.0f} (incremental cash commitment ₹{delta:,.0f}).")
    if change.nps_80ccd_1b_set is not None:
        delta = max(_ZERO, change.nps_80ccd_1b_set - (scen_copy.nps_80ccd_1b or _ZERO))
        cash_outflow += delta
        scen_copy.nps_80ccd_1b = change.nps_80ccd_1b_set
        assumptions.append(f"Sec 80CCD(1B) NPS set to ₹{change.nps_80ccd_1b_set:,.0f} (incremental cash commitment ₹{delta:,.0f}).")
    if change.annual_rent_paid_set is not None:
        scen_copy.annual_rent_paid = change.annual_rent_paid_set
        assumptions.append(f"Annual rent set to ₹{change.annual_rent_paid_set:,.0f}.")
    if change.tds_paid_set is not None:
        scen_copy.tds_paid = change.tds_paid_set
        assumptions.append(f"TDS credit set to ₹{change.tds_paid_set:,.0f}.")

    scen_regime: TaxRegime = change.regime or baseline_regime
    base_calc = calculate_tax(base_copy, baseline_regime, allow_requires_review=allow_requires_review)
    scen_calc = calculate_tax(scen_copy, scen_regime, allow_requires_review=allow_requires_review)

    base_ok = base_calc.status in ("computed", "requires_review")
    scen_ok = scen_calc.status in ("computed", "requires_review")
    base_tax = base_calc.total_tax_liability if base_ok else None
    scen_tax = scen_calc.total_tax_liability if scen_ok else None
    tax_delta = (scen_tax - base_tax) if (base_tax is not None and scen_tax is not None) else None

    warnings = list(dict.fromkeys([*base_calc.warnings, *scen_calc.warnings]))
    if cash_outflow > _ZERO and tax_delta is not None and tax_delta >= _ZERO:
        warnings.append("This scenario commits additional cash without reducing estimated tax liability under the selected regime.")

    return TaxScenarioResult(
        scenario_label=change.label,
        baseline_regime=baseline_regime,
        scenario_regime=scen_regime,
        baseline_tax=base_tax,
        scenario_tax=scen_tax,
        tax_delta=tax_delta,
        estimated_cash_outflow=cash_outflow,
        verified_monthly_surplus=verified_monthly_surplus,
        assumptions=assumptions,
        warnings=warnings,
        baseline=base_calc,
        scenario=scen_calc,
        mutates_profile=False,
    )
