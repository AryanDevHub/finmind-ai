"""fy_2026_27.py — Income-tax Act, 2025 (Tax Year 2026-27) — NOT auto-activated.

Status is explicitly `requires_review`: primary Gazette section-by-section verification and
Finance Act, 2026 amendment confirmation are BLOCKED in this offline environment.
"""
from __future__ import annotations

from decimal import Decimal

from backend.financial.tax.models import RulePackage, SurchargeSlab, TaxSlab

RULE_FY_2026_27 = RulePackage(
    rule_id="in-ind-fy2026-27-draft",
    rule_version="2026.0.0-review",
    financial_year="FY 2026-27",
    assessment_year="AY 2027-28",
    legislation="Income-tax Act, 2025 (DRAFT — Gazette section verification BLOCKED offline)",
    source_urls=(
        "https://www.incometax.gov.in/",
        "https://incometaxindia.gov.in/",
        "https://www.indiacode.nic.in/",
    ),
    status="requires_review",
    effective_from="2026-04-01",
    effective_to="2027-03-31",
    professional_ca_review_completed=False,
    verification_notes=(
        "BLOCKED: Income-tax Act, 2025 commenced 2026-04-01. Headline slabs carry forward from FY 2025-26 per "
        "secondary summaries, but primary Gazette section mappings and Finance Act, 2026 changes could NOT be "
        "independently verified offline. Excluded from default authoritative calculations."
    ),
    new_slabs=(
        TaxSlab(upper_limit=Decimal("400000"), rate=Decimal("0.00"), label="Up to ₹4,00,000"),
        TaxSlab(upper_limit=Decimal("800000"), rate=Decimal("0.05"), label="₹4,00,001 – ₹8,00,000"),
        TaxSlab(upper_limit=Decimal("1200000"), rate=Decimal("0.10"), label="₹8,00,001 – ₹12,00,000"),
        TaxSlab(upper_limit=Decimal("1600000"), rate=Decimal("0.15"), label="₹12,00,001 – ₹16,00,000"),
        TaxSlab(upper_limit=Decimal("2000000"), rate=Decimal("0.20"), label="₹16,00,001 – ₹20,00,000"),
        TaxSlab(upper_limit=Decimal("2400000"), rate=Decimal("0.25"), label="₹20,00,001 – ₹24,00,000"),
        TaxSlab(upper_limit=None, rate=Decimal("0.30"), label="Above ₹24,00,000"),
    ),
    new_standard_deduction=Decimal("75000"),
    new_rebate_threshold=Decimal("1200000"),
    new_rebate_max=Decimal("60000"),
    new_rebate_marginal_relief=True,
    new_surcharge_slabs=(
        SurchargeSlab(threshold=Decimal("5000000"), rate=Decimal("0.10")),
        SurchargeSlab(threshold=Decimal("10000000"), rate=Decimal("0.15")),
        SurchargeSlab(threshold=Decimal("20000000"), rate=Decimal("0.25")),
    ),
    new_surcharge_cap=Decimal("0.25"),
    old_slabs_below_60=(
        TaxSlab(upper_limit=Decimal("250000"), rate=Decimal("0.00"), label="Up to ₹2,50,000"),
        TaxSlab(upper_limit=Decimal("500000"), rate=Decimal("0.05"), label="₹2,50,001 – ₹5,00,000"),
        TaxSlab(upper_limit=Decimal("1000000"), rate=Decimal("0.20"), label="₹5,00,001 – ₹10,00,000"),
        TaxSlab(upper_limit=None, rate=Decimal("0.30"), label="Above ₹10,00,000"),
    ),
    old_slabs_senior=(
        TaxSlab(upper_limit=Decimal("300000"), rate=Decimal("0.00"), label="Up to ₹3,00,000"),
        TaxSlab(upper_limit=Decimal("500000"), rate=Decimal("0.05"), label="₹3,00,001 – ₹5,00,000"),
        TaxSlab(upper_limit=Decimal("1000000"), rate=Decimal("0.20"), label="₹5,00,001 – ₹10,00,000"),
        TaxSlab(upper_limit=None, rate=Decimal("0.30"), label="Above ₹10,00,000"),
    ),
    old_slabs_super_senior=(
        TaxSlab(upper_limit=Decimal("500000"), rate=Decimal("0.00"), label="Up to ₹5,00,000"),
        TaxSlab(upper_limit=Decimal("1000000"), rate=Decimal("0.20"), label="₹5,00,001 – ₹10,00,000"),
        TaxSlab(upper_limit=None, rate=Decimal("0.30"), label="Above ₹10,00,000"),
    ),
    old_standard_deduction=Decimal("50000"),
    old_rebate_threshold=Decimal("500000"),
    old_rebate_max=Decimal("12500"),
    old_rebate_marginal_relief=False,
    old_surcharge_slabs=(
        SurchargeSlab(threshold=Decimal("5000000"), rate=Decimal("0.10")),
        SurchargeSlab(threshold=Decimal("10000000"), rate=Decimal("0.15")),
        SurchargeSlab(threshold=Decimal("20000000"), rate=Decimal("0.25")),
        SurchargeSlab(threshold=Decimal("50000000"), rate=Decimal("0.37")),
    ),
)
