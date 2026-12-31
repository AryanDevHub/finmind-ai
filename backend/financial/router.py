"""router.py — Authenticated, tenant-isolated /api/financial/* API & Phase 4 tool contracts."""
from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.audit import record_audit
from backend.auth import CurrentUser, get_current_user
from backend.database import TaxCalculationRecord, get_session
from backend.financial.capabilities import get_capability_matrix
from backend.financial.knowledge import get_knowledge_entry, search_tax_knowledge
from backend.financial.profile import build_financial_profile_from_db
from backend.financial.tax.calculator import calculate_tax
from backend.financial.tax.comparison import compare_tax_regimes
from backend.financial.tax.eligibility import evaluate_deduction_eligibility, identify_deduction_gaps
from backend.financial.tax.models import TaxProfileInput, TaxRegime, TaxScenarioChange
from backend.financial.tax.registry import DEFAULT_FINANCIAL_YEAR, list_supported_tax_periods
from backend.financial.tax.reporting import build_tax_audit_pack_dict, render_audit_pack_csv
from backend.financial.tax.scenarios import simulate_tax_scenario

router = APIRouter(prefix="/api/financial", tags=["financial-tax"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]


class TaxCalculateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: TaxProfileInput
    regime: TaxRegime = "new"
    allow_requires_review: bool = False
    persist_history: bool = False


class TaxCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: TaxProfileInput
    allow_requires_review: bool = False
    persist_history: bool = False


class TaxEligibilityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: TaxProfileInput
    selected_regime: TaxRegime = "old"
    allow_requires_review: bool = False


class TaxSimulateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: TaxProfileInput
    baseline_regime: TaxRegime = "new"
    change: TaxScenarioChange
    allow_requires_review: bool = False


class KnowledgeSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    financial_year: Annotated[str, StringConstraints(pattern=r"^FY\s*\d{4}-\d{2}$")] | None = None
    legislation: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    include_unverified: bool = False
    include_superseded: bool = False
    top_k: int = Field(default=5, ge=1, le=15)


class AuditPackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: TaxProfileInput
    selected_regime: TaxRegime = "old"
    format: Literal["json", "csv"] = "csv"
    allow_requires_review: bool = False


@router.get("/tax/capabilities")
async def api_tax_capabilities(_user: UserDep) -> dict[str, Any]:
    return {"capabilities": get_capability_matrix()}


@router.get("/tax/periods")
async def api_tax_periods(
    _user: UserDep,
    include_unverified: bool = True,
) -> dict[str, Any]:
    return {
        "default_financial_year": DEFAULT_FINANCIAL_YEAR,
        "periods": list_supported_tax_periods(include_unverified=include_unverified),
    }


@router.get("/profile")
async def api_get_profile(
    session: SessionDep,
    user: UserDep,
    financial_year: Annotated[str, Query(pattern=r"^FY\s*\d{4}-\d{2}$")] = DEFAULT_FINANCIAL_YEAR,
) -> dict[str, Any]:
    return await build_financial_profile_from_db(session, user_id=user.id, financial_year=financial_year)


@router.post("/profile/validate")
async def api_validate_profile(
    profile: TaxProfileInput,
    _user: UserDep,
) -> dict[str, Any]:
    res = compare_tax_regimes(profile, allow_requires_review=True)
    return {
        "status": res.status,
        "missing_fields": res.missing_fields,
        "unsupported_reasons": res.unsupported_reasons,
        "warnings": res.warnings,
    }


@router.post("/tax/calculate")
async def api_calculate_tax(
    req: TaxCalculateRequest,
    session: SessionDep,
    user: UserDep,
) -> dict[str, Any]:
    try:
        out = calculate_tax(req.profile, req.regime, allow_requires_review=req.allow_requires_review)
    except PermissionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None

    if req.persist_history:
        session.add(
            TaxCalculationRecord(
                user_id=user.id,
                calculation_id=out.calculation_id,
                financial_year=out.financial_year,
                rule_id=out.rule_id,
                rule_version=out.rule_version,
                regime=out.regime,
                status=out.status,
                total_tax_liability=out.total_tax_liability,
                input_snapshot_json=req.profile.model_dump(mode="json"),
                result_snapshot_json=out.model_dump(mode="json"),
            )
        )
        await session.commit()
        await record_audit(
            session,
            action="financial.tax.calculate",
            resource_type="tax_calculation",
            resource_id=out.calculation_id,
            outcome="succeeded",
            actor_user_id=user.id,
            metadata={"fy": out.financial_year, "regime": out.regime},
        )
    return out.model_dump(mode="json")


@router.post("/tax/compare")
async def api_compare_tax(
    req: TaxCompareRequest,
    session: SessionDep,
    user: UserDep,
) -> dict[str, Any]:
    try:
        out = compare_tax_regimes(req.profile, allow_requires_review=req.allow_requires_review)
    except PermissionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None

    if req.persist_history:
        session.add(
            TaxCalculationRecord(
                user_id=user.id,
                calculation_id=out.comparison_id,
                financial_year=out.financial_year,
                rule_id=out.rule_id,
                rule_version=out.rule_version,
                regime="comparison",
                status=out.status,
                total_tax_liability=(
                    min(out.new_regime.total_tax_liability, out.old_regime.total_tax_liability)
                    if out.new_regime and out.old_regime and out.status in ("computed", "requires_review")
                    else None
                ),
                input_snapshot_json=req.profile.model_dump(mode="json"),
                result_snapshot_json=out.model_dump(mode="json"),
            )
        )
        await session.commit()
    return out.model_dump(mode="json")


@router.post("/tax/eligibility")
async def api_deduction_eligibility(
    req: TaxEligibilityRequest,
    _user: UserDep,
) -> dict[str, Any]:
    try:
        items = evaluate_deduction_eligibility(
            req.profile, selected_regime=req.selected_regime, allow_requires_review=req.allow_requires_review
        )
    except PermissionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    return {"items": [i.model_dump(mode="json") for i in items]}


@router.post("/tax/gaps")
async def api_deduction_gaps(
    req: TaxEligibilityRequest,
    _user: UserDep,
) -> dict[str, Any]:
    try:
        gaps = identify_deduction_gaps(
            req.profile, selected_regime=req.selected_regime, allow_requires_review=req.allow_requires_review
        )
    except PermissionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    return {"gaps": gaps}


@router.post("/tax/simulate")
async def api_simulate_scenario(
    req: TaxSimulateRequest,
    _user: UserDep,
) -> dict[str, Any]:
    try:
        res = simulate_tax_scenario(
            req.profile,
            req.change,
            baseline_regime=req.baseline_regime,
            allow_requires_review=req.allow_requires_review,
        )
    except PermissionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    return res.model_dump(mode="json")


@router.post("/tax/knowledge/search")
async def api_search_tax_knowledge(
    req: KnowledgeSearchRequest,
    _user: UserDep,
) -> dict[str, Any]:
    hits = search_tax_knowledge(
        req.query,
        financial_year=req.financial_year,
        legislation=req.legislation,
        include_unverified=req.include_unverified,
        include_superseded=req.include_superseded,
        top_k=req.top_k,
    )
    return {
        "domain": "public_tax_knowledge",
        "retrieval_backend": "curated_manifest_lexical_fallback",
        "pgvector_status": "requires_postgres_runtime",
        "hits": hits,
    }


@router.get("/tax/knowledge/{doc_id}")
async def api_get_tax_knowledge_entry(
    doc_id: str,
    _user: UserDep,
) -> dict[str, Any]:
    entry = get_knowledge_entry(doc_id)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tax knowledge entry not found")
    return entry


@router.get("/tax/history")
async def api_tax_history(
    session: SessionDep,
    user: UserDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(TaxCalculationRecord)
            .where(TaxCalculationRecord.user_id == user.id)
            .order_by(desc(TaxCalculationRecord.created_at))
            .limit(limit)
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(r.id),
                "calculation_id": r.calculation_id,
                "financial_year": r.financial_year,
                "rule_id": r.rule_id,
                "rule_version": r.rule_version,
                "regime": r.regime,
                "status": r.status,
                "total_tax_liability": str(r.total_tax_liability) if r.total_tax_liability is not None else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.post("/tax/audit-pack")
async def api_export_audit_pack(
    req: AuditPackRequest,
    session: SessionDep,
    user: UserDep,
) -> Response:
    try:
        cmp_res = compare_tax_regimes(req.profile, allow_requires_review=req.allow_requires_review)
        elig = evaluate_deduction_eligibility(
            req.profile, selected_regime=req.selected_regime, allow_requires_review=req.allow_requires_review
        )
    except PermissionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None

    # Fetch user's open reconciliation findings for inclusion (best effort)
    recon_findings: list[dict[str, Any]] = []
    try:
        prof = await build_financial_profile_from_db(session, user_id=user.id, financial_year=req.profile.financial_year)
        recon_findings = prof.get("reconciliation_findings", [])
    except Exception:
        recon_findings = []

    pack = build_tax_audit_pack_dict(
        profile=req.profile,
        comparison=cmp_res,
        eligibility=elig,
        reconciliation_findings=recon_findings,
    )
    if req.format == "json":
        import json

        return Response(
            content=json.dumps(pack, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="finmind-tax-audit-{req.profile.financial_year.replace(" ", "-").lower()}.json"'},
        )
    csv_body = render_audit_pack_csv(pack)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="finmind-tax-audit-{req.profile.financial_year.replace(" ", "-").lower()}.csv"'},
    )
