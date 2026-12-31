"""capabilities.py — Machine-readable capability matrix for Indian individual taxation scope.

Explicitly communicates what FinMind's deterministic tax engine supports, partially supports,
cannot compute (unsupported), or holds pending primary-law verification (requires_review).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

CapabilityStatus = Literal["SUPPORTED", "PARTIALLY_SUPPORTED", "UNSUPPORTED", "REQUIRES_REVIEW"]


class CapabilityItem(BaseModel):
    capability_id: str
    category: str
    label: str
    status: CapabilityStatus
    required_inputs: list[str]
    notes: str
    legal_reference: str | None = None


CAPABILITY_MATRIX: tuple[CapabilityItem, ...] = (
    CapabilityItem(
        capability_id="resident_salaried_income",
        category="income",
        label="Resident Individual — Salary Income (Sec 17(1))",
        status="SUPPORTED",
        required_inputs=["financial_year", "residency_status=resident", "gross_salary"],
        notes="Supports single or aggregated multi-employer salary with standard deduction.",
        legal_reference="Income-tax Act, 1961 — Sec 15–17",
    ),
    CapabilityItem(
        capability_id="savings_and_fd_interest",
        category="income",
        label="Basic Savings & Fixed Deposit Interest (Income from Other Sources)",
        status="SUPPORTED",
        required_inputs=["other_income_interest"],
        notes="Included in gross total income; 80TTA/80TTB eligible under Old Regime only.",
        legal_reference="Sec 56(2), Sec 80TTA / 80TTB",
    ),
    CapabilityItem(
        capability_id="regime_comparison_115bac",
        category="tax",
        label="New Regime (Sec 115BAC) vs Old Regime Comparison",
        status="SUPPORTED",
        required_inputs=["financial_year", "residency_status=resident", "gross_salary", "age_bracket"],
        notes="Runs both regimes on identical facts & FY; includes 87A rebate, marginal relief, surcharge, cess, Sec 288A/288B rounding.",
        legal_reference="Sec 115BAC, Sec 87A, Finance Act 2024/2025",
    ),
    CapabilityItem(
        capability_id="deduction_80c_80d_80ccd1b",
        category="deductions",
        label="Chapter VI-A Core Deductions (80C, 80D, 80CCD(1B), 80TTA/80TTB)",
        status="SUPPORTED",
        required_inputs=["amount", "evidence_status"],
        notes="Applies statutory caps strictly under Old Regime. Never treats raw bank transactions as verified proofs.",
        legal_reference="Sec 80C, 80D, 80CCD(1B), 80TTA, 80TTB",
    ),
    CapabilityItem(
        capability_id="hra_exemption_10_13a",
        category="exemptions",
        label="HRA Exemption (Sec 10(13A)) — Old Regime",
        status="PARTIALLY_SUPPORTED",
        required_inputs=["basic_salary", "hra_received", "annual_rent_paid", "is_metro_city"],
        notes="Computes standard 3-limb statutory minimum when all 4 inputs are present; otherwise stays UNKNOWN/incomplete.",
        legal_reference="Sec 10(13A), Rule 2A",
    ),
    CapabilityItem(
        capability_id="employer_nps_80ccd2",
        category="deductions",
        label="Employer NPS Contribution (Sec 80CCD(2))",
        status="PARTIALLY_SUPPORTED",
        required_inputs=["employer_nps_80ccd2", "basic_salary", "employer_sector"],
        notes="Private-sector cap assumptions require confirming basic salary & employer sector; flagged for review when ambiguous.",
        legal_reference="Sec 80CCD(2)",
    ),
    CapabilityItem(
        capability_id="tds_credit_reconciliation",
        category="reconciliation",
        label="TDS Credit Reconciliation (Form 16 vs Form 26AS / AIS)",
        status="SUPPORTED",
        required_inputs=["tds_paid"],
        notes="Integrates Phase 2 reconciliation findings; warns on conflicting TDS without silently picking a figure.",
        legal_reference="Sec 192, Form 26AS / AIS",
    ),
    CapabilityItem(
        capability_id="fy_2026_27_ita_2025",
        category="periods",
        label="FY 2026-27 (AY 2027-28) — Income-tax Act, 2025",
        status="REQUIRES_REVIEW",
        required_inputs=["financial_year=FY 2026-27"],
        notes="Primary Gazette section-number mapping & CA sign-off pending offline; excluded from default authoritative runs.",
        legal_reference="Income-tax Act, 2025 (verification blocked offline)",
    ),
    CapabilityItem(
        capability_id="capital_gains",
        category="income",
        label="Capital Gains (STCG / LTCG, Equity, Property, Indexation)",
        status="UNSUPPORTED",
        required_inputs=["capital_gains_schedule"],
        notes="Special tax rates (Sec 111A/112/112A) are outside Phase 3 scope. Do not silently estimate.",
        legal_reference="Sec 45–55A, Sec 111A/112/112A",
    ),
    CapabilityItem(
        capability_id="business_or_profession",
        category="income",
        label="Business / Profession Income (PGBP, Presumptive 44AD/44ADA)",
        status="UNSUPPORTED",
        required_inputs=["pnl_and_balance_sheet"],
        notes="Outside salaried individual scope; consult a qualified Chartered Accountant.",
        legal_reference="Sec 28–44DB",
    ),
    CapabilityItem(
        capability_id="foreign_income_dtaa",
        category="residency",
        label="Foreign Income, RSUs / Foreign Assets & DTAA Relief",
        status="UNSUPPORTED",
        required_inputs=["foreign_income_schedule", "schedule_fa"],
        notes="Schedule FA and Sec 90/91 DTAA credits require specialist review.",
        legal_reference="Sec 90, Sec 91",
    ),
    CapabilityItem(
        capability_id="nri_rnor_taxation",
        category="residency",
        label="Non-Resident (NRI) / RNOR / Ambiguous Residency",
        status="UNSUPPORTED",
        required_inputs=["residency_status"],
        notes="Basic exemption, rebate 87A, and source-rule limits differ for NRI/RNOR. Calculation blocked.",
        legal_reference="Sec 6, Sec 87A",
    ),
    CapabilityItem(
        capability_id="house_property_losses",
        category="income",
        label="Income from House Property & Loss Set-off / Carry Forward",
        status="UNSUPPORTED",
        required_inputs=["house_property_schedule"],
        notes="Home-loan Sec 24(b) & let-out rental computations are not yet implemented in Phase 3.",
        legal_reference="Sec 22–27, Sec 71",
    ),
)


def get_capability_matrix() -> list[dict]:
    return [item.model_dump() for item in CAPABILITY_MATRIX]
