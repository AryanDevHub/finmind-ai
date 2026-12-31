"""models.py — Strict Pydantic v2 models using Decimal for all authoritative money math."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ResidencyStatus = Literal["resident", "nri", "rnor", "unknown"]
AgeBracket = Literal["below_60", "senior_60_79", "super_senior_80_plus"]
TaxRegime = Literal["new", "old"]
RulePackageStatus = Literal["active", "historical", "requires_review", "deprecated"]
EmployerSector = Literal["private", "government", "unknown"]
EligibilityStatus = Literal[
    "confirmed_eligible",
    "potentially_eligible",
    "missing_evidence",
    "unsupported",
    "ineligible",
    "requires_professional_review",
]


class TaxSlab(BaseModel):
    model_config = ConfigDict(frozen=True)
    upper_limit: Decimal | None = None  # None = unbounded top slab
    rate: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    label: str


class SurchargeSlab(BaseModel):
    model_config = ConfigDict(frozen=True)
    threshold: Decimal  # strictly exceeds this income
    rate: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))


class RulePackage(BaseModel):
    model_config = ConfigDict(frozen=True)
    rule_id: str
    rule_version: str
    financial_year: str
    assessment_year: str
    legislation: str
    source_urls: tuple[str, ...]
    status: RulePackageStatus
    effective_from: str
    effective_to: str
    professional_ca_review_completed: bool = False
    verification_notes: str

    # New regime
    new_slabs: tuple[TaxSlab, ...]
    new_standard_deduction: Decimal
    new_rebate_threshold: Decimal
    new_rebate_max: Decimal
    new_rebate_marginal_relief: bool = True
    new_surcharge_slabs: tuple[SurchargeSlab, ...]
    new_surcharge_cap: Decimal = Decimal("0.25")

    # Old regime
    old_slabs_below_60: tuple[TaxSlab, ...]
    old_slabs_senior: tuple[TaxSlab, ...]
    old_slabs_super_senior: tuple[TaxSlab, ...]
    old_standard_deduction: Decimal
    old_rebate_threshold: Decimal
    old_rebate_max: Decimal
    old_rebate_marginal_relief: bool = False
    old_surcharge_slabs: tuple[SurchargeSlab, ...]

    # Shared
    cess_rate: Decimal = Decimal("0.04")
    cap_80c: Decimal = Decimal("150000")
    cap_80d_self_below_60: Decimal = Decimal("25000")
    cap_80d_self_senior: Decimal = Decimal("50000")
    cap_80d_parents_below_60: Decimal = Decimal("25000")
    cap_80d_parents_senior: Decimal = Decimal("50000")
    cap_80ccd_1b: Decimal = Decimal("50000")
    cap_80tta: Decimal = Decimal("10000")
    cap_80ttb: Decimal = Decimal("50000")
    employer_nps_80ccd2_pct_new_private: Decimal = Decimal("0.14")
    employer_nps_80ccd2_pct_old_private: Decimal = Decimal("0.10")
    employer_nps_80ccd2_pct_govt: Decimal = Decimal("0.14")


class EmployerSalaryRecord(BaseModel):
    employer_name: str
    gross_salary: Decimal = Field(ge=Decimal("0"))
    tds_deducted: Decimal | None = Field(default=None, ge=Decimal("0"))
    source_document_id: str | None = None
    confirmed: bool = False


class TaxProfileInput(BaseModel):
    """Canonical tax input — missing facts stay None (unknown), never fabricated defaults."""

    model_config = ConfigDict(extra="forbid")

    financial_year: str = Field(pattern=r"^FY\s*\d{4}-\d{2}$")
    residency_status: ResidencyStatus = "resident"
    age_bracket: AgeBracket = "below_60"
    employer_sector: EmployerSector = "unknown"

    # Income (INR Decimal)
    gross_salary: Decimal | None = Field(default=None, ge=Decimal("0"))
    basic_salary: Decimal | None = Field(default=None, ge=Decimal("0"))
    hra_received: Decimal | None = Field(default=None, ge=Decimal("0"))
    other_income_interest: Decimal | None = Field(default=None, ge=Decimal("0"))
    other_income_misc: Decimal | None = Field(default=None, ge=Decimal("0"))

    # Unsupported income presence flags (blocks silent estimation!)
    has_capital_gains: bool = False
    has_business_income: bool = False
    has_foreign_income: bool = False
    has_house_property_income_or_loss: bool = False

    # Exemptions & Deductions (raw claimed/evidenced amounts; None = unknown)
    annual_rent_paid: Decimal | None = Field(default=None, ge=Decimal("0"))
    is_metro_city: bool | None = None
    deduction_80c: Decimal | None = Field(default=None, ge=Decimal("0"))
    deduction_80d_self: Decimal | None = Field(default=None, ge=Decimal("0"))
    deduction_80d_parents: Decimal | None = Field(default=None, ge=Decimal("0"))
    parents_are_senior: bool = False
    nps_80ccd_1b: Decimal | None = Field(default=None, ge=Decimal("0"))
    employer_nps_80ccd2: Decimal | None = Field(default=None, ge=Decimal("0"))

    # Evidence / confirmation tracking (field_key -> confirmed bool)
    confirmed_fields: dict[str, bool] = Field(default_factory=dict)

    # Tax Credits
    tds_paid: Decimal | None = Field(default=None, ge=Decimal("0"))
    advance_tax_paid: Decimal | None = Field(default=None, ge=Decimal("0"))
    self_assessment_tax_paid: Decimal | None = Field(default=None, ge=Decimal("0"))

    # Multi-employer provenance (optional; used for audit trail)
    employers: list[EmployerSalaryRecord] = Field(default_factory=list)


class SlabLineItem(BaseModel):
    label: str
    rate_pct: Decimal
    taxable_in_slab: Decimal
    tax_amount: Decimal


class DeductionAppliedItem(BaseModel):
    section: str
    claimed: Decimal
    cap: Decimal | None
    allowed: Decimal
    note: str


class TaxCalculationBreakdown(BaseModel):
    calculation_id: str
    rule_id: str
    rule_version: str
    rule_status: RulePackageStatus
    legislation: str
    financial_year: str
    assessment_year: str
    regime: TaxRegime
    regime_label: str
    residency_status: ResidencyStatus
    age_bracket: AgeBracket
    currency: str = "INR"
    status: Literal["computed", "incomplete", "unsupported", "requires_review"]

    gross_salary: Decimal | None = None
    other_income: Decimal = Decimal("0")
    gross_total_income: Decimal | None = None
    standard_deduction: Decimal = Decimal("0")
    hra_exemption: Decimal = Decimal("0")
    chapter_via_deductions: Decimal = Decimal("0")
    deduction_breakdown: list[DeductionAppliedItem] = Field(default_factory=list)

    taxable_income_raw: Decimal | None = None
    taxable_income_rounded_288a: Decimal | None = None
    slab_breakdown: list[SlabLineItem] = Field(default_factory=list)
    slab_tax: Decimal = Decimal("0")
    rebate_87a: Decimal = Decimal("0")
    rebate_marginal_relief: Decimal = Decimal("0")
    tax_after_rebate: Decimal = Decimal("0")
    surcharge_rate_pct: Decimal = Decimal("0")
    surcharge_raw: Decimal = Decimal("0")
    surcharge_marginal_relief: Decimal = Decimal("0")
    surcharge_final: Decimal = Decimal("0")
    health_education_cess: Decimal = Decimal("0")
    total_tax_before_rounding: Decimal = Decimal("0")
    total_tax_liability: Decimal = Decimal("0")

    tds_credit: Decimal | None = None
    other_tax_credits: Decimal = Decimal("0")
    net_payable_or_refund: Decimal | None = None  # + payable, - refund; rounded u/s 288B
    effective_tax_rate_pct: Decimal = Decimal("0")

    assumptions: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    unsupported_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    computed_at: datetime


class RegimeComparisonResult(BaseModel):
    comparison_id: str
    financial_year: str
    assessment_year: str
    rule_id: str
    rule_version: str
    rule_status: RulePackageStatus
    legislation: str
    currency: str = "INR"
    status: Literal["computed", "incomplete", "unsupported", "requires_review"]
    new_regime: TaxCalculationBreakdown | None = None
    old_regime: TaxCalculationBreakdown | None = None
    recommended_regime: TaxRegime | None = None
    tax_savings_inr: Decimal | None = None
    missing_fields: list[str] = Field(default_factory=list)
    unsupported_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    computed_at: datetime


class DeductionEligibilityItem(BaseModel):
    section: str
    title: str
    status: EligibilityStatus
    regime_applicability: Literal["old_only", "both", "new_only", "none"]
    claimed_amount: Decimal | None
    eligible_limit: Decimal | None
    allowed_estimate: Decimal | None
    remaining_headroom: Decimal | None
    legal_reference: str
    required_evidence: list[str]
    rationale: str


class TaxScenarioChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=120)
    regime: TaxRegime | None = None
    gross_salary_delta: Decimal = Decimal("0")
    other_income_interest_delta: Decimal = Decimal("0")
    deduction_80c_set: Decimal | None = Field(default=None, ge=Decimal("0"))
    deduction_80d_self_set: Decimal | None = Field(default=None, ge=Decimal("0"))
    nps_80ccd_1b_set: Decimal | None = Field(default=None, ge=Decimal("0"))
    annual_rent_paid_set: Decimal | None = Field(default=None, ge=Decimal("0"))
    tds_paid_set: Decimal | None = Field(default=None, ge=Decimal("0"))


class TaxScenarioResult(BaseModel):
    scenario_label: str
    baseline_regime: TaxRegime
    scenario_regime: TaxRegime
    baseline_tax: Decimal | None
    scenario_tax: Decimal | None
    tax_delta: Decimal | None  # negative = lower tax
    estimated_cash_outflow: Decimal
    verified_monthly_surplus: Decimal | None = None
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    baseline: TaxCalculationBreakdown | None = None
    scenario: TaxCalculationBreakdown | None = None
    mutates_profile: bool = False
