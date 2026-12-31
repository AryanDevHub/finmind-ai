"""reconciler.py — Evidence-driven deterministic financial reconciliation engine.

Compares actual extracted facts scoped by financial year, entity, and field key.
Never marks reconciliation as passed just because two documents exist.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from backend.documents.schemas import ReconciliationFindingDraft


@dataclass
class DocSnapshot:
    doc_id: str
    title: str
    doc_type: str
    financial_year: str | None
    sha256_hash: str
    is_duplicate: bool = False
    facts: list[dict] = field(default_factory=list)


def _fact_amount(doc: DocSnapshot, field_key: str) -> tuple[Decimal | None, dict | None]:
    for f in doc.facts:
        if f.get("field_key") == field_key and f.get("validation_status") != "rejected":
            raw = f.get("normalized_amount")
            if raw is not None:
                return Decimal(str(raw)), f
    return None, None


def _fact_text(doc: DocSnapshot, field_key: str) -> str | None:
    for f in doc.facts:
        if f.get("field_key") == field_key and f.get("validation_status") != "rejected":
            val = f.get("normalized_text")
            if val:
                return str(val).strip()
    return None


def reconcile_documents(
    docs: list[DocSnapshot],
    *,
    ledger_salary_credits: list[Decimal] | None = None,
) -> list[ReconciliationFindingDraft]:
    """Run deterministic reconciliation across a tenant's active documents."""
    findings: list[ReconciliationFindingDraft] = []

    # 1. Duplicate documents (same SHA-256)
    by_hash: dict[str, list[DocSnapshot]] = {}
    for d in docs:
        by_hash.setdefault(d.sha256_hash, []).append(d)
    for sha, group in by_hash.items():
        if len(group) > 1:
            findings.append(
                ReconciliationFindingDraft(
                    finding_type="duplicate_document",
                    severity="warning",
                    explanation=f"{len(group)} identical document(s) share SHA-256 {sha[:12]}… ({', '.join(g.title for g in group)}).",
                    suggested_action="Remove redundant duplicate upload(s) so facts are not double-counted.",
                    referenced_doc_ids=[g.doc_id for g in group],
                )
            )

    active = [d for d in docs if not d.is_duplicate]

    # 2. Conflicting Financial Years across tax-year documents
    tax_fys = sorted({d.financial_year for d in active if d.doc_type in ("form16", "ais_tis", "form26as") and d.financial_year})
    if len(tax_fys) > 1:
        findings.append(
            ReconciliationFindingDraft(
                finding_type="conflicting_financial_year",
                severity="warning",
                explanation=f"Tax documents span multiple financial years ({', '.join(tax_fys)}). Reconciliation is scoped per FY.",
                suggested_action="Confirm each document's Financial Year before comparing totals.",
                referenced_doc_ids=[d.doc_id for d in active if d.doc_type in ("form16", "ais_tis", "form26as")],
            )
        )

    # 3. Multiple employer Form 16 detection (per FY)
    by_fy_f16: dict[str | None, list[DocSnapshot]] = {}
    for d in active:
        if d.doc_type == "form16":
            by_fy_f16.setdefault(d.financial_year, []).append(d)
    for fy, f16s in by_fy_f16.items():
        employers = {(_fact_text(d, "employer_name") or d.title).lower() for d in f16s}
        if len(f16s) > 1 and len(employers) > 1:
            findings.append(
                ReconciliationFindingDraft(
                    finding_type="multiple_employers",
                    severity="info",
                    financial_year=fy,
                    explanation=f"Detected {len(f16s)} Form 16 documents from distinct employers for {fy or 'unspecified FY'}.",
                    suggested_action="Ensure gross salary and TDS from all employers are aggregated without duplicating standard deduction.",
                    referenced_doc_ids=[d.doc_id for d in f16s],
                )
            )

    # 4. Form 16 vs Form 26AS TDS reconciliation (summed across employers per FY)
    for fy, f16s in by_fy_f16.items():
        f16_tds_vals: list[tuple[Decimal, str, dict]] = []
        for d in f16s:
            amt, fobj = _fact_amount(d, "tds_deducted")
            if amt is not None and fobj is not None:
                f16_tds_vals.append((amt, d.doc_id, fobj))

        docs_26as = [d for d in active if d.doc_type == "form26as" and d.financial_year == fy]
        if docs_26as:
            t26_vals = [(amt, d.doc_id, fobj) for d in docs_26as for amt, fobj in [_fact_amount(d, "tds_deducted")] if amt is not None and fobj is not None]
            if not f16_tds_vals or not t26_vals:
                findings.append(
                    ReconciliationFindingDraft(
                        finding_type="tds_missing_evidence",
                        severity="warning",
                        field_key="tds_deducted",
                        financial_year=fy,
                        explanation=f"Form 16 and Form 26AS exist for {fy or 'FY unknown'}, but TDS amount is missing from one or both.",
                        suggested_action="Enter or verify the extracted TDS values manually.",
                        referenced_doc_ids=[d.doc_id for d in f16s + docs_26as],
                    )
                )
            else:
                sum_f16 = sum((x[0] for x in f16_tds_vals), Decimal("0"))
                sum_26as = sum((x[0] for x in t26_vals), Decimal("0"))
                diff = sum_f16 - sum_26as
                if abs(diff) > Decimal("1.00"):
                    findings.append(
                        ReconciliationFindingDraft(
                            finding_type="form16_vs_26as_tds_mismatch",
                            severity="high",
                            field_key="tds_deducted",
                            financial_year=fy,
                            computed_difference=diff,
                            explanation=f"TDS mismatch for {fy or 'FY unknown'}: Form 16 total ₹{sum_f16:,.2f} vs Form 26AS ₹{sum_26as:,.2f} (diff ₹{abs(diff):,.2f}).",
                            suggested_action="Verify Q4 TDS deposit status with employer before filing ITR.",
                            referenced_fact_ids=[str(x[2].get("id", "")) for x in f16_tds_vals + t26_vals if x[2].get("id")],
                            referenced_doc_ids=[x[1] for x in f16_tds_vals + t26_vals],
                            evidence_quotes=[str(x[2].get("evidence_quote", ""))[:200] for x in f16_tds_vals + t26_vals if x[2].get("evidence_quote")],
                        )
                    )
                else:
                    findings.append(
                        ReconciliationFindingDraft(
                            finding_type="form16_vs_26as_tds_matched",
                            severity="info",
                            field_key="tds_deducted",
                            financial_year=fy,
                            computed_difference=diff,
                            explanation=f"Form 16 TDS (₹{sum_f16:,.2f}) reconciles with Form 26AS (₹{sum_26as:,.2f}) within ₹1 tolerance for {fy or 'FY unknown'}.",
                            suggested_action="Confirm extracted values against official source PDFs.",
                            referenced_doc_ids=[x[1] for x in f16_tds_vals + t26_vals],
                        )
                    )

        # 5. Form 16 vs AIS/TIS TDS reconciliation
        docs_ais = [d for d in active if d.doc_type == "ais_tis" and d.financial_year == fy]
        if docs_ais:
            ais_vals = [(amt, d.doc_id, fobj) for d in docs_ais for amt, fobj in [_fact_amount(d, "tds_deducted")] if amt is not None and fobj is not None]
            if f16_tds_vals and ais_vals:
                sum_f16 = sum((x[0] for x in f16_tds_vals), Decimal("0"))
                sum_ais = sum((x[0] for x in ais_vals), Decimal("0"))
                diff = sum_f16 - sum_ais
                if abs(diff) > Decimal("1.00"):
                    findings.append(
                        ReconciliationFindingDraft(
                            finding_type="form16_vs_ais_tds_mismatch",
                            severity="high",
                            field_key="tds_deducted",
                            financial_year=fy,
                            computed_difference=diff,
                            explanation=f"TDS mismatch for {fy or 'FY unknown'}: Form 16 ₹{sum_f16:,.2f} vs AIS/TIS ₹{sum_ais:,.2f} (diff ₹{abs(diff):,.2f}).",
                            suggested_action="Submit feedback on AIS or reconcile employer TDS filing.",
                            referenced_doc_ids=[x[1] for x in f16_tds_vals + ais_vals],
                        )
                    )
                else:
                    findings.append(
                        ReconciliationFindingDraft(
                            finding_type="form16_vs_ais_tds_matched",
                            severity="info",
                            field_key="tds_deducted",
                            financial_year=fy,
                            computed_difference=diff,
                            explanation=f"Form 16 TDS (₹{sum_f16:,.2f}) reconciles with AIS/TIS (₹{sum_ais:,.2f}) for {fy or 'FY unknown'}.",
                            suggested_action="Confirm extracted values against official statements.",
                            referenced_doc_ids=[x[1] for x in f16_tds_vals + ais_vals],
                        )
                    )

    # 6. Bank statement balance consistency & duplicate txn references
    for d in active:
        if d.doc_type not in ("bank_statement", "csv_statement"):
            continue
        op, _ = _fact_amount(d, "opening_balance")
        cl, _ = _fact_amount(d, "closing_balance")
        cr, _ = _fact_amount(d, "total_credits")
        dr, _ = _fact_amount(d, "total_debits")
        if None not in (op, cl, cr, dr):
            expected = (op or Decimal("0")) + (cr or Decimal("0")) - (dr or Decimal("0"))
            diff = expected - (cl or Decimal("0"))
            if abs(diff) > Decimal("0.50"):
                findings.append(
                    ReconciliationFindingDraft(
                        finding_type="bank_balance_mismatch",
                        severity="high",
                        field_key="closing_balance",
                        financial_year=d.financial_year,
                        computed_difference=diff,
                        explanation=f"Statement '{d.title}' does not reconcile: opening (₹{op:,.2f}) + credits (₹{cr:,.2f}) - debits (₹{dr:,.2f}) = ₹{expected:,.2f}, closing = ₹{cl:,.2f} (diff ₹{abs(diff):,.2f}).",
                        suggested_action="Inspect missing rows, multi-page breaks, or reversed Dr/Cr signs.",
                        referenced_doc_ids=[d.doc_id],
                    )
                )
        dup_ref = _fact_text(d, "duplicate_txn_references")
        if dup_ref:
            findings.append(
                ReconciliationFindingDraft(
                    finding_type="duplicate_transaction_reference",
                    severity="warning",
                    field_key="duplicate_txn_references",
                    financial_year=d.financial_year,
                    explanation=f"Statement '{d.title}' contains duplicate transaction reference(s): {dup_ref}.",
                    suggested_action="Verify whether repeated references are genuine reversals or duplicate export rows.",
                    referenced_doc_ids=[d.doc_id],
                )
            )

    # 7. Missing supporting proof for claimed 80D / rent
    has_rent_receipt = any(d.doc_type == "rent_receipt" for d in active)
    has_80d_receipt = any(d.doc_type == "health_insurance_receipt" for d in active)
    for d in active:
        if d.doc_type == "form16":
            c80d, _ = _fact_amount(d, "deduction_80d")
            if c80d and c80d > 0 and not has_80d_receipt:
                findings.append(
                    ReconciliationFindingDraft(
                        finding_type="missing_supporting_evidence",
                        severity="warning",
                        field_key="deduction_80d",
                        financial_year=d.financial_year,
                        explanation=f"Form 16 declares Sec 80D deduction (₹{c80d:,.2f}) with no supporting health insurance receipt in vault.",
                        suggested_action="Upload the insurer premium receipt before claiming 80D.",
                        referenced_doc_ids=[d.doc_id],
                    )
                )
            chra, _ = _fact_amount(d, "hra_received")
            if chra and chra > 0 and not has_rent_receipt:
                findings.append(
                    ReconciliationFindingDraft(
                        finding_type="missing_supporting_evidence",
                        severity="info",
                        field_key="hra_received",
                        financial_year=d.financial_year,
                        explanation=f"HRA component present (₹{chra:,.2f}) with no rent receipts uploaded.",
                        suggested_action="Upload rent receipts (and landlord PAN if annual rent > ₹1L) if claiming Old Regime HRA.",
                        referenced_doc_ids=[d.doc_id],
                    )
                )

    # 8. Optional salary slip vs ledger credits consistency
    if ledger_salary_credits:
        ledger_total = sum(ledger_salary_credits, Decimal("0"))
        for d in active:
            if d.doc_type == "salary_slip":
                net, _ = _fact_amount(d, "net_salary")
                if net is not None and ledger_total > 0 and all(abs(c - net) > Decimal("100") for c in ledger_salary_credits):
                    findings.append(
                        ReconciliationFindingDraft(
                            finding_type="salary_ledger_unmatched",
                            severity="info",
                            field_key="net_salary",
                            financial_year=d.financial_year,
                            explanation=f"Salary slip net pay (₹{net:,.2f}) does not closely match any single ledger salary credit within ₹100.",
                            suggested_action="Verify if bank sync covers the salary period or if reimbursements were paid separately.",
                            referenced_doc_ids=[d.doc_id],
                        )
                    )

    return findings
