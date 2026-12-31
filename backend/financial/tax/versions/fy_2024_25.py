"""fy_2024_25.py — Finance (No. 2) Act, 2024 (FY 2024-25 / AY 2025-26) verified rule package."""
from __future__ import annotations

from decimal import Decimal

from backend.financial.tax.models import RulePackage, SurchargeSlab, TaxSlab

RULE_FY_2024_25 = RulePackage(
    rule_id="in-ind-fy2024-25",
    rule_version="2024.2.0",
    financial_year="FY 2024-25",
    assessment_year="AY 2025-26",
    legislation="Income-tax Act, 1961 as amended by Finance (No. 2) Act, 2024",
    source_urls=(
        "https://www.incometax.gov.in/",
        "https://incometaxindia.gov.in/",
        "https://www.indiacode.nic.in/",
    ),
    status="historical",
    effective_from="2024-04-01",
    effective_to="2025-03-31",
    professional_ca_review_completed=False,
    verification_notes=(
        "Rates match published Finance (No. 2) Act, 2024 slabs (0-3-7-10-12-15L), ₹75k new standard deduction, "
        "and ₹25k Sec 87A rebate up to ₹7,00,000 with marginal relief. Qualified CA sign-off not yet completed."
    ),
    new_slabs=(
        TaxSlab(upper_limit=Decimal("300000"), rate=Decimal("0.00"), label="Up to ₹3,00,000"),
        TaxSlab(upper_limit=Decimal("700000"), rate=Decimal("0.05"), label="₹3,00,001 – ₹7,00,000"),
        TaxSlab(upper_limit=Decimal("1000000"), rate=Decimal("0.10"), label="₹7,00,001 – ₹10,00,000"),
        TaxSlab(upper_limit=Decimal("1200000"), rate=Decimal("0.15"), label="₹10,00,001 – ₹12,00,000"),
        TaxSlab(upper_limit=Decimal("1500000"), rate=Decimal("0.20"), label="₹12,00,001 – ₹15,00,000"),
        TaxSlab(upper_limit=None, rate=Decimal("0.30"), label="Above ₹15,00,000"),
    ),
    new_standard_deduction=Decimal("75000"),
    new_rebate_threshold=Decimal("700000"),
    new_rebate_max=Decimal("25000"),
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
