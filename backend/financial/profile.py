"""profile.py — Canonical evidence-grounded FinancialProfile builder (Phase 2 -> Phase 3 bridge).

Design rules:
  - Builds facts from Phase 2 `ExtractedFinancialFact` + `FinancialProfile` confirmed JSON.
  - Preserves material conflicts explicitly (NEVER silently overwrites conflicting TDS/salary values).
  - Never auto-promotes raw bank transactions into tax deductions.
  - Missing facts remain `None` (unknown).
"""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import (
    ExtractedFinancialFact,
    FactEvidence,
    FinancialDocument,
    FinancialProfile,
    ReconciliationFinding,
)
from backend.financial.tax.models import TaxProfileInput
from backend.money import to_decimal

# Mapping from Phase 2 extracted field keys -> canonical TaxProfileInput fields
_FACT_TO_PROFILE: dict[str, str] = {
    "gross_salary": "gross_salary",
    "basic_salary": "basic_salary",
    "hra_received": "hra_received",
    "tds_deducted": "tds_paid",
    "deduction_80c": "deduction_80c",
    "deduction_80d": "deduction_80d_self",
    "nps_80ccd_1b": "nps_80ccd_1b",
    "annual_rent": "annual_rent_paid",
    "interest_income": "other_income_interest",
}


class CanonicalFactView(dict):
    """Lightweight serializable fact summary retaining provenance & conflict state."""


async def build_financial_profile_from_db(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    financial_year: str,
) -> dict[str, Any]:
    """Assemble tenant-scoped FinancialProfile with evidence provenance, conflicts, and completeness."""
    docs = (
        await session.execute(
            select(FinancialDocument).where(
                FinancialDocument.user_id == user_id,
                FinancialDocument.status.notin_(("CANCELLED", "FAILED")),
            )
        )
    ).scalars().all()
    active_doc_ids = {d.id for d in docs}
    doc_titles = {d.id: d.original_filename for d in docs}
    doc_types = {d.id: d.doc_type for d in docs}

    facts = (
        await session.execute(
            select(ExtractedFinancialFact).where(
                ExtractedFinancialFact.user_id == user_id,
                ExtractedFinancialFact.financial_year == financial_year,
                ExtractedFinancialFact.confirmation_status != "rejected",
            )
        )
    ).scalars().all()
    facts = [f for f in facts if f.document_id in active_doc_ids]

    ev_rows = (
        await session.execute(select(FactEvidence).where(FactEvidence.user_id == user_id))
    ).scalars().all()
    ev_by_fact: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for ev in ev_rows:
        ev_by_fact.setdefault(ev.fact_id, []).append(
            {"page_number": ev.page_number, "quote": ev.quote}
        )

    prof_row = (
        await session.execute(
            select(FinancialProfile).where(
                FinancialProfile.user_id == user_id,
                FinancialProfile.financial_year == financial_year,
            )
        )
    ).scalar_one_or_none()
    confirmed_json = dict(prof_row.confirmed_facts_json) if prof_row and prof_row.confirmed_facts_json else {}

    findings = (
        await session.execute(
            select(ReconciliationFinding).where(
                ReconciliationFinding.user_id == user_id,
                ReconciliationFinding.resolution_status == "open",
            )
        )
    ).scalars().all()
    fy_findings = [
        {
            "id": str(fn.id),
            "finding_type": fn.finding_type,
            "severity": fn.severity,
            "field_key": fn.field_key,
            "financial_year": fn.financial_year,
            "computed_difference": str(fn.computed_difference) if fn.computed_difference is not None else None,
            "explanation": fn.explanation,
            "suggested_action": fn.suggested_action,
            "resolution_status": fn.resolution_status,
        }
        for fn in findings
        if fn.financial_year in (None, financial_year)
    ]

    # Group candidate facts by canonical profile field (deduplicating same doc/amount)
    by_field: dict[str, list[dict[str, Any]]] = {}
    for f in facts:
        target = _FACT_TO_PROFILE.get(f.field_key)
        if not target or f.normalized_amount is None:
            continue
        amt = to_decimal(str(f.normalized_amount))
        by_field.setdefault(target, []).append(
            {
                "fact_id": str(f.id),
                "document_id": str(f.document_id),
                "doc_title": doc_titles.get(f.document_id, ""),
                "doc_type": doc_types.get(f.document_id, ""),
                "field_key": f.field_key,
                "amount": str(amt),
                "currency": f.currency or "INR",
                "confirmation_status": f.confirmation_status,
                "validation_status": f.validation_status,
                "evidence": ev_by_fact.get(f.id, []),
                "updated_at": f.updated_at.isoformat() if f.updated_at else None,
            }
        )

    profile_kwargs: dict[str, Any] = {"financial_year": financial_year}
    confirmed_fields: dict[str, bool] = {}
    conflicts: list[dict[str, Any]] = []
    provenance: dict[str, list[dict[str, Any]]] = {}

    for target, candidates in by_field.items():
        provenance[target] = candidates
        confirmed = [c for c in candidates if c["confirmation_status"] in ("confirmed", "corrected")]
        pool = confirmed if confirmed else candidates
        distinct_amounts = {Decimal(c["amount"]) for c in pool}
        if len(distinct_amounts) > 1:
            # Never silently pick one value when distinct sources materially conflict!
            conflicts.append(
                {
                    "field": target,
                    "values": [c["amount"] for c in pool],
                    "sources": [c["doc_title"] for c in pool],
                    "message": f"Conflicting values extracted for '{target}' ({', '.join(c['amount'] for c in pool)}); resolve manually before authoritative tax calculation.",
                }
            )
            profile_kwargs[target] = None
            confirmed_fields[target] = False
        else:
            profile_kwargs[target] = next(iter(distinct_amounts))
            confirmed_fields[target] = bool(confirmed)

    # Apply explicit confirmed_facts_json entries for fields without conflict
    conflict_fields = {c["field"] for c in conflicts}
    for raw_k, meta in confirmed_json.items():
        target = _FACT_TO_PROFILE.get(raw_k)
        if not target or target in conflict_fields:
            continue
        if isinstance(meta, dict) and meta.get("value") is not None:
            try:
                dec = to_decimal(str(meta["value"]))
                if dec is not None and profile_kwargs.get(target) is None:
                    profile_kwargs[target] = dec
                    confirmed_fields[target] = True
            except ValueError:
                pass

    profile_kwargs["confirmed_fields"] = confirmed_fields
    tax_input = TaxProfileInput(**profile_kwargs)

    required_fields = ["gross_salary", "tds_paid"]
    present_req = [k for k in required_fields if getattr(tax_input, k) is not None]
    missing_req = [k for k in required_fields if getattr(tax_input, k) is None]

    return {
        "financial_year": financial_year,
        "profile": tax_input.model_dump(mode="json"),
        "provenance": provenance,
        "conflicts": conflicts,
        "reconciliation_findings": fy_findings,
        "completeness": {
            "required_present": present_req,
            "required_missing": missing_req,
            "has_conflicts": bool(conflicts),
            "ready_for_comparison": tax_input.gross_salary is not None and not conflicts,
            "source_document_count": len(docs),
        },
        "notes": [
            "Raw bank transactions are never automatically classified as tax deductions.",
            "Missing values remain null (unknown); conflicts require explicit user review.",
        ],
    }
