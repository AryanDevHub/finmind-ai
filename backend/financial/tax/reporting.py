"""reporting.py — Auditable JSON & formula-safe CSV Tax Audit Pack exporter."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any

from backend.financial.capabilities import get_capability_matrix
from backend.financial.tax.models import DeductionEligibilityItem, RegimeComparisonResult, TaxProfileInput

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (OWASP CSV Injection defense)."""
    text = "" if value is None else str(value)
    if text and text[0] in _FORMULA_PREFIXES:
        return "'" + text
    return text


def build_tax_audit_pack_dict(
    *,
    profile: TaxProfileInput,
    comparison: RegimeComparisonResult,
    eligibility: list[DeductionEligibilityItem],
    reconciliation_findings: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "disclaimer": (
            "DECISION-SUPPORT REPORT ONLY — NOT a filed income tax return, official government document, "
            "or certified Chartered Accountant opinion."
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "comparison_id": comparison.comparison_id,
        "financial_year": comparison.financial_year,
        "assessment_year": comparison.assessment_year,
        "rule_id": comparison.rule_id,
        "rule_version": comparison.rule_version,
        "rule_status": comparison.rule_status,
        "legislation": comparison.legislation,
        "status": comparison.status,
        "profile_snapshot": profile.model_dump(mode="json"),
        "regime_comparison": comparison.model_dump(mode="json"),
        "deduction_eligibility": [e.model_dump(mode="json") for e in eligibility],
        "reconciliation_findings": reconciliation_findings,
        "unsupported_scenarios": [
            c["label"] for c in get_capability_matrix() if c["status"] == "UNSUPPORTED"
        ],
    }


def render_audit_pack_csv(pack: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL)
    writer.writerow(["Section", "Item", "Value / Status", "Details"])
    writer.writerow(["Disclaimer", "Notice", "NOT_AN_OFFICIAL_RETURN", csv_safe_cell(pack["disclaimer"])])
    writer.writerow(["Metadata", "Comparison ID", csv_safe_cell(pack["comparison_id"]), f"{pack['financial_year']} / {pack['assessment_year']}"])
    writer.writerow(["Metadata", "Rule Package", csv_safe_cell(f"{pack['rule_id']} v{pack['rule_version']}"), csv_safe_cell(pack["legislation"])])
    writer.writerow(["Metadata", "Generated At", csv_safe_cell(pack["generated_at"]), csv_safe_cell(pack["rule_status"])])

    cmp_data = pack.get("regime_comparison") or {}
    for key, label in (("new_regime", "New Regime (115BAC)"), ("old_regime", "Old Regime")):
        r = cmp_data.get(key)
        if not r:
            writer.writerow(["Tax Summary", label, "UNKNOWN", "Incomplete or unsupported"])
            continue
        writer.writerow(["Tax Summary", f"{label} — Taxable Income", csv_safe_cell(r.get("taxable_income_rounded_288a")), "Rounded u/s 288A"])
        writer.writerow(["Tax Summary", f"{label} — Total Tax Liability", csv_safe_cell(r.get("total_tax_liability")), "Rounded u/s 288B"])
        writer.writerow(["Tax Summary", f"{label} — TDS Credit", csv_safe_cell(r.get("tds_credit")), "Unknown if blank"])
        writer.writerow(["Tax Summary", f"{label} — Net Payable/Refund", csv_safe_cell(r.get("net_payable_or_refund")), "+ payable / - refund"])

    for e in pack.get("deduction_eligibility") or []:
        writer.writerow([
            "Deduction Eligibility",
            csv_safe_cell(e.get("section")),
            csv_safe_cell(e.get("status")),
            csv_safe_cell(f"Claimed={e.get('claimed_amount')} Limit={e.get('eligible_limit')} — {e.get('rationale')}"),
        ])

    for f in pack.get("reconciliation_findings") or []:
        writer.writerow([
            "Reconciliation",
            csv_safe_cell(f.get("finding_type")),
            csv_safe_cell(f.get("severity")),
            csv_safe_cell(f.get("explanation")),
        ])

    return buf.getvalue()
