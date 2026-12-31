"""comparison.py — Old vs New regime comparison on identical facts and financial year."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from backend.financial.tax.calculator import calculate_tax
from backend.financial.tax.models import RegimeComparisonResult, TaxProfileInput
from backend.financial.tax.registry import get_rule_package


def compare_tax_regimes(
    profile: TaxProfileInput,
    *,
    allow_requires_review: bool = False,
) -> RegimeComparisonResult:
    """Compare New Regime vs Old Regime strictly on the same financial year and input snapshot."""
    pkg = get_rule_package(profile.financial_year, allow_requires_review=allow_requires_review)
    new_res = calculate_tax(profile, "new", rule_package=pkg, allow_requires_review=allow_requires_review)
    old_res = calculate_tax(profile, "old", rule_package=pkg, allow_requires_review=allow_requires_review)
    now = datetime.now(timezone.utc)

    cmp_id = "cmp_" + hashlib.sha256(
        json.dumps({"n": new_res.calculation_id, "o": old_res.calculation_id}, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]

    merged_warnings = list(dict.fromkeys([*new_res.warnings, *old_res.warnings]))
    merged_missing = list(dict.fromkeys([*new_res.missing_fields, *old_res.missing_fields]))
    merged_unsupported = list(dict.fromkeys([*new_res.unsupported_reasons, *old_res.unsupported_reasons]))

    if new_res.status == "unsupported" or old_res.status == "unsupported":
        return RegimeComparisonResult(
            comparison_id=cmp_id,
            financial_year=pkg.financial_year,
            assessment_year=pkg.assessment_year,
            rule_id=pkg.rule_id,
            rule_version=pkg.rule_version,
            rule_status=pkg.status,
            legislation=pkg.legislation,
            status="unsupported",
            new_regime=new_res,
            old_regime=old_res,
            missing_fields=merged_missing,
            unsupported_reasons=merged_unsupported,
            warnings=merged_warnings,
            computed_at=now,
        )

    if new_res.status == "incomplete" or old_res.status == "incomplete":
        return RegimeComparisonResult(
            comparison_id=cmp_id,
            financial_year=pkg.financial_year,
            assessment_year=pkg.assessment_year,
            rule_id=pkg.rule_id,
            rule_version=pkg.rule_version,
            rule_status=pkg.status,
            legislation=pkg.legislation,
            status="incomplete",
            new_regime=new_res,
            old_regime=old_res,
            missing_fields=merged_missing,
            warnings=merged_warnings,
            computed_at=now,
        )

    recommended = "new" if new_res.total_tax_liability <= old_res.total_tax_liability else "old"
    savings = abs(new_res.total_tax_liability - old_res.total_tax_liability)
    out_status = "requires_review" if pkg.status == "requires_review" else "computed"

    return RegimeComparisonResult(
        comparison_id=cmp_id,
        financial_year=pkg.financial_year,
        assessment_year=pkg.assessment_year,
        rule_id=pkg.rule_id,
        rule_version=pkg.rule_version,
        rule_status=pkg.status,
        legislation=pkg.legislation,
        status=out_status,
        new_regime=new_res,
        old_regime=old_res,
        recommended_regime=recommended,
        tax_savings_inr=savings,
        missing_fields=merged_missing,
        warnings=merged_warnings,
        computed_at=now,
    )
