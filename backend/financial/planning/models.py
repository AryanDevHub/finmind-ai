"""models.py — Strict Pydantic v2 contracts with Decimal money & epistemic provenance labels."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Provenance = Literal["verified", "extracted", "user_entered", "estimated", "unknown"]
RecurringStatus = Literal[
    "confirmed",
    "inferred",
    "irregular",
    "potential_subscription",
    "recurring_income",
    "discontinued",
    "uncertain",
]
Cadence = Literal["weekly", "monthly", "quarterly", "annual", "irregular"]
InsightSeverity = Literal["info", "warning", "high", "critical"]
InsightResolution = Literal["open", "snoozed", "dismissed", "resolved"]
GoalPriority = Literal["essential", "high", "medium", "low"]


class SourcedDecimal(BaseModel):
    value: Decimal | None = None
    provenance: Provenance = "unknown"
    note: str | None = None


class FinancialPositionSnapshot(BaseModel):
    as_of_date: date
    currency: str = "INR"
    monthly_income: SourcedDecimal
    monthly_essential_expense: SourcedDecimal
    monthly_discretionary_expense: SourcedDecimal
    monthly_total_expense: SourcedDecimal
    monthly_surplus: Decimal | None = None
    savings_rate_pct: Decimal | None = None
    essential_expense_ratio_pct: Decimal | None = None
    debt_service_ratio_pct: Decimal | None = None
    liquid_cash_reserve: SourcedDecimal
    total_monthly_emi: Decimal = Decimal("0")
    total_outstanding_debt: Decimal | None = None
    total_allocated_goal_balances: Decimal = Decimal("0")
    unallocated_cash_reserve: Decimal | None = None
    active_goals_count: int = 0
    transfers_excluded_count: int = 0
    refunds_netted_amount: Decimal = Decimal("0")
    missing_fields: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class LoanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(default="Loan", min_length=1, max_length=80)
    principal: Decimal = Field(gt=Decimal("0"))
    annual_interest_rate_pct: Decimal = Field(ge=Decimal("0"), le=Decimal("60"))
    tenure_months: int = Field(ge=1, le=600)
    extra_monthly_payment: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    one_time_prepayment: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    prepayment_month: int = Field(default=1, ge=1, le=600)


class AmortizationRow(BaseModel):
    month_number: int
    opening_balance: Decimal
    emi_paid: Decimal
    extra_paid: Decimal
    principal_component: Decimal
    interest_component: Decimal
    closing_balance: Decimal


class LoanScheduleResult(BaseModel):
    label: str
    principal: Decimal
    annual_interest_rate_pct: Decimal
    tenure_months: int
    monthly_emi: Decimal
    actual_months_to_payoff: int
    total_interest: Decimal
    total_payment: Decimal
    months_saved_vs_base: int = 0
    interest_saved_vs_base: Decimal = Decimal("0")
    schedule: list[AmortizationRow] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class GoalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal_id: str | None = None
    title: str = Field(min_length=1, max_length=100)
    category: Literal["emergency", "education", "travel", "major_purchase", "loan_repayment", "general_savings"] = "general_savings"
    target_amount: Decimal = Field(gt=Decimal("0"))
    allocated_balance: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    target_date: date | None = None
    planned_monthly_contribution: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    expected_annual_return_pct: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("30"))
    priority: GoalPriority = "medium"


class GoalEvaluation(BaseModel):
    goal_id: str | None = None
    title: str
    category: str
    target_amount: Decimal
    allocated_balance: Decimal
    remaining_amount: Decimal
    months_to_target: int | None
    required_monthly_contribution: Decimal | None
    planned_monthly_contribution: Decimal
    estimated_completion_months: int | None
    monthly_gap: Decimal | None  # positive = behind schedule
    status: Literal["achieved", "on_track", "behind_schedule", "unfunded", "invalid_date"]
    assumptions: list[str] = Field(default_factory=list)


class EmergencyReserveResult(BaseModel):
    liquid_cash_reserve: Decimal | None
    monthly_essential_expense: Decimal | None
    months_covered: Decimal | None
    target_months: int
    target_amount: Decimal | None
    shortfall_or_surplus: Decimal | None  # + surplus, - shortfall
    status: Literal["strong", "adequate", "low", "critical", "unknown"]
    assumptions: list[str] = Field(default_factory=list)


class PlanningScenarioChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=120)
    horizon_months: int = Field(default=12, ge=1, le=120)
    salary_delta_monthly: Decimal = Decimal("0")
    salary_pct_change: Decimal = Decimal("0")
    new_monthly_emi: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    one_time_purchase: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    recurring_investment_delta: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    expense_reduction_monthly: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    income_interruption_months: int = Field(default=0, ge=0, le=36)
    annual_inflation_pct: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("25"))
    tax_saving_monthly_effect: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class PlanningScenarioResult(BaseModel):
    label: str
    horizon_months: int
    baseline_monthly_surplus: Decimal | None
    scenario_monthly_surplus: Decimal | None
    monthly_surplus_delta: Decimal | None
    baseline_cumulative_surplus: Decimal | None
    scenario_cumulative_surplus: Decimal | None
    cumulative_impact: Decimal | None
    inflation_adjusted_cumulative: Decimal | None
    reserve_months_after_purchase: Decimal | None
    affordability_signal: Literal["comfortable", "tight", "deficit", "unknown"]
    assumptions: list[str] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    mutates_records: bool = False


class RecurringPattern(BaseModel):
    pattern_id: str
    merchant_normalized: str
    direction: Literal["expense", "income"]
    cadence: Cadence
    average_amount: Decimal
    min_amount: Decimal
    max_amount: Decimal
    occurrence_count: int
    last_seen_date: date
    next_expected_date: date | None
    category: str
    classification: RecurringStatus
    confidence: Decimal
    amount_increased_pct: Decimal | None = None
    sample_transaction_ids: list[str] = Field(default_factory=list)


class CashflowProjectionPoint(BaseModel):
    period_label: str
    days_from_start: int
    projected_income: Decimal
    projected_recurring_expense: Decimal
    projected_discretionary_expense: Decimal
    projected_goal_contributions: Decimal
    net_cashflow: Decimal
    cumulative_net_cashflow: Decimal
    projected_balance: Decimal | None = None  # None if opening balance is unknown!


class FinancialInsightItem(BaseModel):
    fingerprint: str
    event_type: str
    severity: InsightSeverity
    detected_at: datetime
    period_label: str
    impact_amount: Decimal | None = None
    currency: str = "INR"
    title: str
    explanation: str
    suggested_action: str
    evidence_ids: list[str] = Field(default_factory=list)
    resolution_status: InsightResolution = "open"
