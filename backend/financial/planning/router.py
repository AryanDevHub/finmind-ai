"""router.py — Authenticated /api/planning/* endpoints (pure deterministic planning & proactive insights)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field

from backend.auth import CurrentUser, get_current_user
from backend.financial.planning.cashflow import compute_financial_position
from backend.financial.planning.emergency_fund import compute_emergency_reserve
from backend.financial.planning.goals import evaluate_goal_portfolio
from backend.financial.planning.insights import generate_proactive_insights
from backend.financial.planning.loans import compare_debt_strategies, generate_loan_schedule, render_amortization_csv
from backend.financial.planning.models import (
    FinancialPositionSnapshot,
    GoalInput,
    LoanInput,
    PlanningScenarioChange,
)
from backend.financial.planning.projections import project_cashflow
from backend.financial.planning.recurring import detect_recurring_patterns
from backend.financial.planning.scenarios import evaluate_planning_scenario

router = APIRouter(prefix="/api/planning", tags=["financial-planning"])

UserDep = Annotated[CurrentUser, Depends(get_current_user)]


class PositionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transactions: list[dict[str, Any]] = Field(default_factory=list, max_length=2000)
    month_prefix: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    liquid_cash_reserve: Decimal | None = Field(default=None, ge=Decimal("0"))
    reserve_provenance: str = "user_entered"
    monthly_emi: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    outstanding_debt: Decimal | None = Field(default=None, ge=Decimal("0"))
    allocated_goal_balances: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    active_goals_count: int = Field(default=0, ge=0)


class DebtCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    loans: list[LoanInput] = Field(min_length=1, max_length=10)
    extra_monthly_budget: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class GoalPortfolioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goals: list[GoalInput] = Field(max_length=20)
    available_monthly_surplus: Decimal | None = None
    liquid_cash_reserve: Decimal | None = Field(default=None, ge=Decimal("0"))


class ReserveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    liquid_cash_reserve: Decimal | None = Field(default=None, ge=Decimal("0"))
    monthly_essential_expense: Decimal | None = Field(default=None, ge=Decimal("0"))
    target_months: int = Field(default=6, ge=1, le=36)


class ScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline: FinancialPositionSnapshot
    change: PlanningScenarioChange


class RecurringRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transactions: list[dict[str, Any]] = Field(default_factory=list, max_length=3000)
    amount_variance_pct: Decimal = Field(default=Decimal("0.15"), ge=Decimal("0"), le=Decimal("0.5"))


class ProjectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    opening_balance: Decimal | None = None
    transactions: list[dict[str, Any]] = Field(default_factory=list, max_length=3000)
    monthly_discretionary_baseline: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    monthly_goal_contributions: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class InsightsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position: FinancialPositionSnapshot
    budgets: list[dict[str, Any]] = Field(default_factory=list)
    goals: list[GoalInput] = Field(default_factory=list)
    transactions: list[dict[str, Any]] = Field(default_factory=list, max_length=2000)
    reconciliation_findings: list[dict[str, Any]] = Field(default_factory=list)
    target_reserve_months: int = Field(default=6, ge=1, le=36)


@router.post("/position")
async def api_position(req: PositionRequest, _user: UserDep) -> dict[str, Any]:
    snap = compute_financial_position(
        transactions=req.transactions,
        as_of_date=date.today(),
        month_prefix=req.month_prefix,
        liquid_cash_reserve=req.liquid_cash_reserve,
        reserve_provenance=req.reserve_provenance,
        monthly_emi=req.monthly_emi,
        outstanding_debt=req.outstanding_debt,
        allocated_goal_balances=req.allocated_goal_balances,
        active_goals_count=req.active_goals_count,
    )
    return snap.model_dump(mode="json")


@router.post("/loans/schedule")
async def api_loan_schedule(loan: LoanInput, _user: UserDep) -> dict[str, Any]:
    try:
        return generate_loan_schedule(loan).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None


@router.post("/loans/schedule/csv")
async def api_loan_schedule_csv(loan: LoanInput, _user: UserDep) -> Response:
    try:
        res = generate_loan_schedule(loan)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    return Response(
        content=render_amortization_csv(res),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="finmind-amortization-schedule.csv"'},
    )


@router.post("/loans/compare")
async def api_compare_debts(req: DebtCompareRequest, _user: UserDep) -> dict[str, Any]:
    return compare_debt_strategies(req.loans, req.extra_monthly_budget)


@router.post("/goals/evaluate")
async def api_goals_evaluate(req: GoalPortfolioRequest, _user: UserDep) -> dict[str, Any]:
    return evaluate_goal_portfolio(
        req.goals,
        as_of_date=date.today(),
        available_monthly_surplus=req.available_monthly_surplus,
        liquid_cash_reserve=req.liquid_cash_reserve,
    )


@router.post("/emergency-reserve")
async def api_emergency_reserve(req: ReserveRequest, _user: UserDep) -> dict[str, Any]:
    return compute_emergency_reserve(
        liquid_cash_reserve=req.liquid_cash_reserve,
        monthly_essential_expense=req.monthly_essential_expense,
        target_months=req.target_months,
    ).model_dump(mode="json")


@router.post("/scenarios/simulate")
async def api_simulate_planning_scenario(req: ScenarioRequest, _user: UserDep) -> dict[str, Any]:
    return evaluate_planning_scenario(req.baseline, req.change).model_dump(mode="json")


@router.post("/recurring/detect")
async def api_detect_recurring(req: RecurringRequest, _user: UserDep) -> dict[str, Any]:
    pats = detect_recurring_patterns(req.transactions, as_of_date=date.today(), amount_variance_pct=req.amount_variance_pct)
    return {"patterns": [p.model_dump(mode="json") for p in pats], "count": len(pats)}


@router.post("/projections/cashflow")
async def api_project_cashflow(req: ProjectionRequest, _user: UserDep) -> dict[str, Any]:
    pats = detect_recurring_patterns(req.transactions, as_of_date=date.today())
    return project_cashflow(
        opening_balance=req.opening_balance,
        recurring_patterns=pats,
        monthly_discretionary_baseline=req.monthly_discretionary_baseline,
        monthly_goal_contributions=req.monthly_goal_contributions,
    )


@router.post("/insights/evaluate")
async def api_evaluate_insights(req: InsightsRequest, _user: UserDep) -> dict[str, Any]:
    reserve = compute_emergency_reserve(
        liquid_cash_reserve=req.position.liquid_cash_reserve.value,
        monthly_essential_expense=req.position.monthly_essential_expense.value,
        target_months=req.target_reserve_months,
    )
    pats = detect_recurring_patterns(req.transactions, as_of_date=req.position.as_of_date)
    from backend.financial.planning.goals import evaluate_goal

    g_evals = [evaluate_goal(g, as_of_date=req.position.as_of_date) for g in req.goals]
    items = generate_proactive_insights(
        position=req.position,
        emergency_reserve=reserve,
        budgets=req.budgets,
        recurring_patterns=pats,
        goal_evaluations=g_evals,
        reconciliation_findings=req.reconciliation_findings,
        transactions=req.transactions,
    )
    return {"insights": [i.model_dump(mode="json") for i in items], "count": len(items)}
