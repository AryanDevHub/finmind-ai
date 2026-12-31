"""loans.py — Deterministic fixed-rate EMI, amortization schedule, prepayment & strategy comparison."""
from __future__ import annotations

import csv
import io
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from backend.financial.planning.models import AmortizationRow, LoanInput, LoanScheduleResult
from backend.financial.tax.reporting import csv_safe_cell

_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_TWELVE = Decimal("12")


def _q2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def compute_fixed_emi(principal: Decimal, annual_rate_pct: Decimal, tenure_months: int) -> Decimal:
    """Standard reducing-balance fixed monthly EMI in Decimal. Handles 0% interest cleanly."""
    if principal <= _ZERO:
        raise ValueError("principal must be positive")
    if annual_rate_pct < _ZERO:
        raise ValueError("annual_interest_rate_pct cannot be negative")
    if tenure_months < 1:
        raise ValueError("tenure_months must be >= 1")
    if annual_rate_pct == _ZERO:
        return _q2(principal / Decimal(tenure_months))
    r = annual_rate_pct / (_HUNDRED * _TWELVE)
    pow_val = (_ONE + r) ** tenure_months
    emi = principal * r * pow_val / (pow_val - _ONE)
    return _q2(emi)


def generate_loan_schedule(loan: LoanInput, *, include_rows: bool = True) -> LoanScheduleResult:
    emi = compute_fixed_emi(loan.principal, loan.annual_interest_rate_pct, loan.tenure_months)
    r = loan.annual_interest_rate_pct / (_HUNDRED * _TWELVE)
    balance = _q2(loan.principal)
    total_interest = _ZERO
    total_paid = _ZERO
    rows: list[AmortizationRow] = []
    month = 0

    while balance > _ZERO and month < loan.tenure_months + 1:
        month += 1
        opening = balance
        interest = _q2(opening * r) if r > _ZERO else _ZERO
        scheduled_principal = emi - interest
        if scheduled_principal >= opening:
            principal_comp = opening
            emi_actual = _q2(opening + interest)
            extra = _ZERO
        else:
            principal_comp = scheduled_principal
            emi_actual = emi
            extra = loan.extra_monthly_payment
            if loan.one_time_prepayment > _ZERO and month == loan.prepayment_month:
                extra += loan.one_time_prepayment
            extra = min(extra, _q2(opening - principal_comp))
        closing = _q2(max(_ZERO, opening - principal_comp - extra))
        total_interest += interest
        total_paid += emi_actual + extra
        if include_rows:
            rows.append(
                AmortizationRow(
                    month_number=month,
                    opening_balance=opening,
                    emi_paid=emi_actual,
                    extra_paid=_q2(extra),
                    principal_component=_q2(principal_comp),
                    interest_component=interest,
                    closing_balance=closing,
                )
            )
        balance = closing
        if balance <= Decimal("0.01"):
            balance = _ZERO

    months_saved = 0
    interest_saved = _ZERO
    if loan.extra_monthly_payment > _ZERO or loan.one_time_prepayment > _ZERO:
        base_loan = loan.model_copy(update={"extra_monthly_payment": _ZERO, "one_time_prepayment": _ZERO})
        base_res = generate_loan_schedule(base_loan, include_rows=False)
        months_saved = max(0, base_res.actual_months_to_payoff - month)
        interest_saved = _q2(max(_ZERO, base_res.total_interest - total_interest))

    return LoanScheduleResult(
        label=loan.label,
        principal=_q2(loan.principal),
        annual_interest_rate_pct=loan.annual_interest_rate_pct,
        tenure_months=loan.tenure_months,
        monthly_emi=emi,
        actual_months_to_payoff=month,
        total_interest=_q2(total_interest),
        total_payment=_q2(total_paid),
        months_saved_vs_base=months_saved,
        interest_saved_vs_base=interest_saved,
        schedule=rows,
        assumptions=[
            "Standard monthly reducing-balance compounding; does not model bank reset dates, penalties, or daily rest.",
            "Decision-support calculation only — verify final terms with your lender.",
        ],
    )


def compare_debt_strategies(loans: list[LoanInput], extra_monthly_budget: Decimal) -> dict[str, Any]:
    """Compare Avalanche (highest APR first) vs Snowball (lowest principal first) payoff order."""
    if not loans:
        return {"status": "empty", "avalanche": None, "snowball": None}

    def _sim(order_key) -> dict[str, Any]:
        states = [
            {"label": l.label, "balance": _q2(l.principal), "r": l.annual_interest_rate_pct / (_HUNDRED * _TWELVE), "emi": compute_fixed_emi(l.principal, l.annual_interest_rate_pct, l.tenure_months), "apr": l.annual_interest_rate_pct}
            for l in loans
        ]
        states.sort(key=order_key)
        total_int = _ZERO
        months = 0
        while any(s["balance"] > _ZERO for s in states) and months < 600:
            months += 1
            pool = extra_monthly_budget
            for s in states:
                if s["balance"] <= _ZERO:
                    continue
                interest = _q2(s["balance"] * s["r"]) if s["r"] > _ZERO else _ZERO
                total_int += interest
                pay = min(s["balance"] + interest, s["emi"])
                s["balance"] = max(_ZERO, _q2(s["balance"] + interest - pay))
            # Apply extra budget strictly in strategy order
            for s in states:
                if pool <= _ZERO or s["balance"] <= _ZERO:
                    continue
                apply_amt = min(pool, s["balance"])
                s["balance"] = _q2(s["balance"] - apply_amt)
                pool -= apply_amt
        return {"months_to_debt_free": months, "total_interest": str(_q2(total_int)), "payoff_order": [s["label"] for s in states]}

    avalanche = _sim(lambda s: -s["apr"])
    snowball = _sim(lambda s: s["balance"])
    return {
        "status": "computed",
        "extra_monthly_budget": str(_q2(extra_monthly_budget)),
        "avalanche": avalanche,
        "snowball": snowball,
        "interest_saved_avalanche_vs_snowball": str(_q2(Decimal(snowball["total_interest"]) - Decimal(avalanche["total_interest"]))),
        "assumptions": ["Assumes constant interest rates and zero prepayment penalties."],
    }


def render_amortization_csv(result: LoanScheduleResult) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL)
    writer.writerow(["Month", "Opening Balance", "EMI Paid", "Extra Paid", "Principal", "Interest", "Closing Balance"])
    for row in result.schedule:
        writer.writerow([
            csv_safe_cell(row.month_number),
            csv_safe_cell(row.opening_balance),
            csv_safe_cell(row.emi_paid),
            csv_safe_cell(row.extra_paid),
            csv_safe_cell(row.principal_component),
            csv_safe_cell(row.interest_component),
            csv_safe_cell(row.closing_balance),
        ])
    return buf.getvalue()
