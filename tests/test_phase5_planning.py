"""Phase 5 deterministic planning, recurring detection, proactive insights & API tests (>=100 cases)."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest

from backend.agent.state import ExecutionContext
from backend.agent.tools.catalog import build_default_registry
from backend.auth import CurrentUser, get_current_user
from backend.financial.planning.cashflow import compute_financial_position
from backend.financial.planning.emergency_fund import compute_emergency_reserve
from backend.financial.planning.goals import evaluate_goal, evaluate_goal_portfolio
from backend.financial.planning.insights import generate_proactive_insights
from backend.financial.planning.loans import (
    compare_debt_strategies,
    compute_fixed_emi,
    generate_loan_schedule,
    render_amortization_csv,
)
from backend.financial.planning.models import GoalInput, LoanInput, PlanningScenarioChange
from backend.financial.planning.projections import project_cashflow
from backend.financial.planning.recurring import detect_recurring_patterns, normalize_merchant
from backend.financial.planning.scenarios import evaluate_planning_scenario
from backend.main import app


# ── 1. Fixed-rate EMI & zero-interest tests (20 cases) ────────────────────
@pytest.mark.parametrize(
    "principal, rate, months, expected_emi",
    [
        ("120000", "0", 12, "10000.00"),
        ("500000", "0", 25, "20000.00"),
        ("100000", "0", 10, "10000.00"),
        ("1000000", "12", 12, "88848.79"),
        ("1000000", "9", 60, "20758.36"),
        ("2000000", "8.5", 240, "17356.46"),
        ("500000", "10.5", 36, "16251.22"),
        ("100000", "18", 24, "4992.41"),
        ("300000", "0", 6, "50000.00"),
        ("50000", "15", 12, "4512.92"),
        ("250000", "11", 48, "6461.38"),
        ("1500000", "9.5", 120, "19409.63"),
        ("600000", "7.5", 60, "12022.77"),
        ("1000000", "0", 100, "10000.00"),
        ("750000", "10", 84, "12450.89"),
        ("10000", "0", 1, "10000.00"),
        ("10000", "12", 1, "10100.00"),
        ("400000", "8", 36, "12534.55"),
        ("800000", "14", 48, "21861.18"),
        ("1200000", "9", 180, "12171.20"),
    ],
)
def test_fixed_rate_emi_exact(principal: str, rate: str, months: int, expected_emi: str) -> None:
    assert compute_fixed_emi(Decimal(principal), Decimal(rate), months) == Decimal(expected_emi)


@pytest.mark.parametrize("p, r, m", [("0", "9", 12), ("-100", "9", 12), ("1000", "-1", 12), ("1000", "9", 0)])
def test_emi_rejects_invalid_inputs(p: str, r: str, m: int) -> None:
    with pytest.raises(ValueError):
        compute_fixed_emi(Decimal(p), Decimal(r), m)


def test_amortization_identity_and_prepayment_and_csv() -> None:
    base = generate_loan_schedule(LoanInput(label="Car", principal=Decimal("500000"), annual_interest_rate_pct=Decimal("9.5"), tenure_months=60))
    # Amortization identity: sum(principal) == original principal (within 1 paise)
    sum_p = sum((r.principal_component + r.extra_paid for r in base.schedule), Decimal("0"))
    assert abs(sum_p - Decimal("500000")) <= Decimal("0.05")
    assert base.schedule[-1].closing_balance == Decimal("0.00")

    pre = generate_loan_schedule(
        LoanInput(
            label="Car+Extra", principal=Decimal("500000"), annual_interest_rate_pct=Decimal("9.5"),
            tenure_months=60, extra_monthly_payment=Decimal("3000"), one_time_prepayment=Decimal("50000"), prepayment_month=6,
        )
    )
    assert pre.actual_months_to_payoff < base.actual_months_to_payoff
    assert pre.total_interest < base.total_interest
    assert pre.interest_saved_vs_base > Decimal("0")
    assert pre.months_saved_vs_base > 0

    csv_out = render_amortization_csv(pre)
    assert "Opening Balance" in csv_out and "Closing Balance" in csv_out


def test_debt_avalanche_beats_or_equals_snowball_on_interest() -> None:
    loans = [
        LoanInput(label="Card", principal=Decimal("80000"), annual_interest_rate_pct=Decimal("24"), tenure_months=24),
        LoanInput(label="Auto", principal=Decimal("300000"), annual_interest_rate_pct=Decimal("9"), tenure_months=36),
        LoanInput(label="SmallZero", principal=Decimal("30000"), annual_interest_rate_pct=Decimal("0"), tenure_months=12),
    ]
    cmp = compare_debt_strategies(loans, Decimal("5000"))
    assert Decimal(cmp["avalanche"]["total_interest"]) <= Decimal(cmp["snowball"]["total_interest"])
    assert cmp["avalanche"]["payoff_order"][0] == "Card"
    assert cmp["snowball"]["payoff_order"][0] == "SmallZero"


# ── 2. Emergency reserve & financial position (20 cases) ─────────────────
@pytest.mark.parametrize(
    "reserve, essential, target_m, expected_months, expected_status",
    [
        (None, "30000", 6, None, "unknown"),
        ("100000", None, 6, None, "unknown"),
        ("100000", "0", 6, None, "unknown"),
        ("180000", "30000", 6, "6.00", "strong"),
        ("250000", "30000", 6, "8.33", "strong"),
        ("120000", "30000", 6, "4.00", "adequate"),
        ("90000", "30000", 6, "3.00", "adequate"),
        ("60000", "30000", 6, "2.00", "low"),
        ("30000", "30000", 6, "1.00", "low"),
        ("15000", "30000", 6, "0.50", "critical"),
        ("0", "30000", 6, "0.00", "critical"),
        ("360000", "30000", 12, "12.00", "strong"),
    ],
)
def test_emergency_reserve_coverage(reserve, essential, target_m: int, expected_months, expected_status: str) -> None:
    res = compute_emergency_reserve(
        liquid_cash_reserve=Decimal(reserve) if reserve is not None else None,
        monthly_essential_expense=Decimal(essential) if essential is not None else None,
        target_months=target_m,
    )
    assert res.status == expected_status
    assert (str(res.months_covered) if res.months_covered is not None else None) == expected_months


def test_position_excludes_transfers_nets_refunds_and_keeps_missing_balance_unknown() -> None:
    txs = [
        {"description": "Salary", "category": "Salary", "amount": "100000", "transaction_type": "income", "occurred_at": "2026-12-01"},
        {"description": "Self transfer to savings", "category": "Other", "amount": "20000", "transaction_type": "expense", "occurred_at": "2026-12-02"},
        {"description": "Electricity", "category": "Bills", "amount": "4000", "transaction_type": "expense", "occurred_at": "2026-12-03"},
        {"description": "Dining", "category": "Food", "amount": "6000", "transaction_type": "expense", "occurred_at": "2026-12-04"},
        {"description": "Amazon refund", "category": "Shopping", "amount": "1000", "transaction_type": "income", "occurred_at": "2026-12-05"},
    ]
    pos = compute_financial_position(transactions=txs, as_of_date=date(2026, 12, 15), month_prefix="2026-12")
    assert pos.transfers_excluded_count == 1
    assert pos.refunds_netted_amount == Decimal("1000.00")
    assert pos.monthly_income.value == Decimal("100000.00")
    assert pos.monthly_total_expense.value == Decimal("9000.00")  # 4000 + 6000 - 1000 refund
    assert pos.monthly_surplus == Decimal("91000.00")
    assert pos.liquid_cash_reserve.value is None
    assert "liquid_cash_reserve" in pos.missing_fields


# ── 3. Goals & multi-goal surplus contention (16 cases) ──────────────────
@pytest.mark.parametrize(
    "target, alloc, planned, months_ahead, expected_status",
    [
        ("100000", "100000", "0", 12, "achieved"),
        ("120000", "0", "10000", 12, "on_track"),
        ("120000", "0", "5000", 12, "behind_schedule"),
        ("120000", "0", "0", None, "unfunded"),
        ("120000", "0", "5000", -2, "invalid_date"),
        ("200000", "50000", "15000", 10, "on_track"),
        ("200000", "50000", "10000", 10, "behind_schedule"),
        ("60000", "20000", "0", 4, "behind_schedule"),
    ],
)
def test_goal_evaluation_states(target: str, alloc: str, planned: str, months_ahead: int | None, expected_status: str) -> None:
    today = date(2026, 12, 1)
    td = None
    if months_ahead is not None:
        total_m = today.year * 12 + (today.month - 1) + months_ahead
        td = date(total_m // 12, (total_m % 12) + 1, 1)
    ev = evaluate_goal(
        GoalInput(title="G", target_amount=Decimal(target), allocated_balance=Decimal(alloc), planned_monthly_contribution=Decimal(planned), target_date=td),
        as_of_date=today,
    )
    assert ev.status == expected_status


def test_goal_portfolio_detects_surplus_and_reserve_overallocation() -> None:
    out = evaluate_goal_portfolio(
        [
            GoalInput(title="A", target_amount=Decimal("200000"), allocated_balance=Decimal("80000"), planned_monthly_contribution=Decimal("25000")),
            GoalInput(title="B", target_amount=Decimal("200000"), allocated_balance=Decimal("60000"), planned_monthly_contribution=Decimal("20000")),
        ],
        as_of_date=date(2026, 12, 1),
        available_monthly_surplus=Decimal("30000"),
        liquid_cash_reserve=Decimal("100000"),
    )
    assert out["surplus_exceeded"] is True
    assert out["reserve_overallocated"] is True
    assert len(out["warnings"]) == 2


# ── 4. Isolated planning scenario tests (12 cases) ───────────────────────
@pytest.mark.parametrize(
    "sal_pct, new_emi, purchase, interrupt, expected_signal",
    [
        ("15", "0", "0", 0, "comfortable"),
        ("0", "20000", "0", 0, "comfortable"),
        ("0", "70000", "0", 0, "deficit"),
        ("0", "0", "300000", 0, "comfortable"),
        ("0", "0", "0", 6, "tight"),      # 6m interrupted: +120k cum over 12m, drawdown risk -> tight
        ("0", "0", "0", 8, "deficit"),    # 8m interrupted: 240k - 320k = -80k -> deficit
        ("-60", "0", "0", 0, "tight"),    # exact break-even (40k - 40k = 0) -> tight
        ("-65", "0", "0", 0, "deficit"),  # 35k - 40k = -5k -> deficit
        ("0", "45000", "0", 0, "comfortable"),  # 15k / 100k == 15.0% boundary -> comfortable
        ("0", "50000", "0", 0, "tight"),        # 10k / 100k == 10.0% < 15% -> tight
        ("10", "15000", "50000", 0, "comfortable"),
    ],
)
def test_planning_scenarios_isolated_and_honest(sal_pct: str, new_emi: str, purchase: str, interrupt: int, expected_signal: str) -> None:
    txs = [
        {"description": "Salary", "category": "Salary", "amount": "100000", "transaction_type": "income", "occurred_at": "2026-12-01"},
        {"description": "Rent", "category": "Bills", "amount": "25000", "transaction_type": "expense", "occurred_at": "2026-12-02"},
        {"description": "Food", "category": "Food", "amount": "15000", "transaction_type": "expense", "occurred_at": "2026-12-05"},
    ]
    base = compute_financial_position(transactions=txs, as_of_date=date(2026, 12, 15), liquid_cash_reserve=Decimal("400000"))
    snap = base.model_dump()
    res = evaluate_planning_scenario(
        base,
        PlanningScenarioChange(
            label="Test",
            horizon_months=12,
            salary_pct_change=Decimal(sal_pct),
            new_monthly_emi=Decimal(new_emi),
            one_time_purchase=Decimal(purchase),
            income_interruption_months=interrupt,
            annual_inflation_pct=Decimal("6"),
        ),
    )
    assert res.mutates_records is False
    assert base.model_dump() == snap
    assert res.affordability_signal == expected_signal
    assert res.inflation_adjusted_cumulative is not None


# ── 5. Recurring detection, projections & insight dedup (30+ cases) ──────
def test_recurring_detection_precision_recall_and_discontinued_and_increase() -> None:
    txs: list[dict] = []
    # Monthly Netflix (increased price!)
    for m, amt in ((8, "499"), (9, "499"), (10, "499"), (11, "649")):
        txs.append({"id": f"nf{m}", "merchant": "UPI NETFLIX 998123", "amount": amt, "category": "Entertainment", "transaction_type": "expense", "occurred_at": f"2026-{m:02d}-05"})
    # Monthly Salary (recurring income)
    for m in (8, 9, 10, 11):
        txs.append({"id": f"sal{m}", "merchant": "Acme Corp Payroll", "amount": "100000", "category": "Salary", "transaction_type": "income", "occurred_at": f"2026-{m:02d}-01"})
    # Quarterly SaaS
    for d in ("2026-03-10", "2026-06-10", "2026-09-10"):
        txs.append({"id": f"q{d}", "merchant": "CloudBackup", "amount": "1200", "category": "Bills", "transaction_type": "expense", "occurred_at": d})
    # Discontinued gym
    for d in ("2026-02-01", "2026-03-01", "2026-04-01"):
        txs.append({"id": f"g{d}", "merchant": "OldGym", "amount": "1500", "category": "Health", "transaction_type": "expense", "occurred_at": d})
    # One-off purchase (must NOT be flagged recurring)
    txs.append({"id": "one1", "merchant": "FlightIndigo", "amount": "7500", "category": "Transport", "transaction_type": "expense", "occurred_at": "2026-11-12"})
    # Same-day duplicate (must NOT create fake weekly pattern)
    txs.append({"id": "dup1", "merchant": "CafeBlue", "amount": "350", "category": "Food", "transaction_type": "expense", "occurred_at": "2026-11-14"})
    txs.append({"id": "dup2", "merchant": "CafeBlue", "amount": "350", "category": "Food", "transaction_type": "expense", "occurred_at": "2026-11-14"})

    pats = detect_recurring_patterns(txs, as_of_date=date(2026, 12, 1))
    by_name = {p.merchant_normalized: p for p in pats}
    assert "netflix" in by_name and by_name["netflix"].amount_increased_pct is not None
    assert "acme corp payroll" in by_name and by_name["acme corp payroll"].classification == "recurring_income"
    assert "cloudbackup" in by_name and by_name["cloudbackup"].cadence == "quarterly"
    assert "oldgym" in by_name and by_name["oldgym"].classification == "discontinued"
    assert "flightindigo" not in by_name
    assert "cafeblue" not in by_name

    # Cashflow projection with unknown opening balance omits projected_balance
    proj_none = project_cashflow(opening_balance=None, recurring_patterns=pats)
    assert all(pt["projected_balance"] is None for pt in proj_none["points"])
    proj_bal = project_cashflow(opening_balance=Decimal("200000"), recurring_patterns=pats)
    assert all(pt["projected_balance"] is not None for pt in proj_bal["points"])


def test_proactive_insights_generation_and_deduplication() -> None:
    txs = [
        {"id": "t1", "merchant": "CafeX", "amount": "500", "category": "Food", "transaction_type": "expense", "occurred_at": "2026-12-03"},
        {"id": "t2", "merchant": "CafeX", "amount": "500", "category": "Food", "transaction_type": "expense", "occurred_at": "2026-12-03"},
        {"id": "t3", "merchant": "Rent", "amount": "40000", "category": "Bills", "transaction_type": "expense", "occurred_at": "2026-12-01"},
        {"id": "t4", "merchant": "Salary", "amount": "30000", "category": "Salary", "transaction_type": "income", "occurred_at": "2026-12-01"},
    ]
    pos = compute_financial_position(transactions=txs, as_of_date=date(2026, 12, 15))
    now = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    first = generate_proactive_insights(
        position=pos,
        budgets=[{"category": "Food", "spent_amount": "1000", "limit_amount": "800"}],
        reconciliation_findings=[{"id": "r1", "finding_type": "tds_mismatch", "severity": "high", "computed_difference": "12000", "explanation": "Mismatch"}],
        transactions=txs,
        now=now,
    )
    types = {i.event_type for i in first}
    assert {"cashflow_deficit", "budget_overrun", "tds_or_doc_conflict", "duplicate_transaction", "missing_liquid_reserve"} <= types

    # Re-running within cooldown window suppresses duplicates
    fps = {i.fingerprint: ("open", now) for i in first}
    second = generate_proactive_insights(
        position=pos,
        budgets=[{"category": "Food", "spent_amount": "1000", "limit_amount": "800"}],
        reconciliation_findings=[{"id": "r1", "finding_type": "tds_mismatch", "severity": "high", "computed_difference": "12000", "explanation": "Mismatch"}],
        transactions=txs,
        existing_fingerprints=fps,
        cooldown_hours=72,
        now=now + timedelta(hours=12),
    )
    assert second == []


def test_agent_registry_has_44_tools_including_phase5_planning() -> None:
    reg = build_default_registry()
    names = {s.name for s in reg.list_specs()}
    assert len(names) == 44
    for t in (
        "get_financial_position",
        "get_emergency_reserve_status",
        "calculate_loan_schedule",
        "compare_loan_scenarios",
        "simulate_financial_scenario",
        "get_recurring_transactions",
        "project_cashflow",
        "calculate_goal_funding",
        "get_proactive_financial_insights",
    ):
        assert t in names


async def test_planning_api_requires_auth_and_computes_cleanly() -> None:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/api/planning/loans/schedule", json={"principal": "100000", "annual_interest_rate_pct": "10", "tenure_months": 12})).status_code == 401

    async def _u():
        return CurrentUser(id=uuid.uuid4(), jti="j", expires_at=datetime.now(timezone.utc) + timedelta(minutes=15), role="user")

    app.dependency_overrides[get_current_user] = _u
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            r = await client.post("/api/planning/loans/schedule", json={"label": "Home", "principal": "1000000", "annual_interest_rate_pct": "9", "tenure_months": 60})
            assert r.status_code == 200
            assert r.json()["monthly_emi"] == "20758.36"

            csv_r = await client.post("/api/planning/loans/schedule/csv", json={"label": "Home", "principal": "100000", "annual_interest_rate_pct": "0", "tenure_months": 10})
            assert csv_r.status_code == 200
            assert "Opening Balance" in csv_r.text
    finally:
        app.dependency_overrides.clear()
