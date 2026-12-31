"""router.py — Authenticated FastAPI router for Phase 2 Document Intelligence & Evidence Vault (/api/documents/*)."""
from __future__ import annotations

import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import CurrentUser, get_current_user, get_redis
from backend.celery_app import celery_app
from backend.database import (
    DocumentPage,
    ExtractedFinancialFact,
    ExtractionJob,
    FactEvidence,
    FinancialDocument,
    ReconciliationFinding,
    get_session,
)
from backend.documents import service
from backend.documents.schemas import (
    DocumentDetailOut,
    DocumentMetadataUpdate,
    DocumentRetrievalRequest,
    DocumentSummaryOut,
    DocumentUploadResponse,
    ExtractedFactOut,
    FactEvidenceOut,
    FactReviewRequest,
    FindingResolveRequest,
    ReconciliationFindingOut,
    RetrievalHit,
)
from backend.documents.storage import get_document_storage
from backend.documents.validation import MAX_PDF_BYTES, DocumentValidationError
from backend.settings import get_settings

router = APIRouter(prefix="/api/documents", tags=["documents"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]

_UPLOAD_LIMIT_PER_HOUR = 30


async def _enforce_upload_rl(redis: Redis, user_id: uuid.UUID) -> None:
    key = f"doc_upload_rl:{user_id}"
    try:
        async with redis.pipeline(transaction=False) as p:
            p.incr(key)
            p.expire(key, 3600, nx=True)
            cnt, _ = await p.execute()
        if cnt > _UPLOAD_LIMIT_PER_HOUR:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Upload rate limit reached (max 30/hour).")
    except RedisError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Rate limiter unavailable; upload temporarily paused.") from None


def _dispatch_doc_job(doc_id: str, user_id: str, job_id: str) -> None:
    celery_app.send_task("finmind.process_document", args=[doc_id, user_id, job_id])


def _fact_to_out(fact: ExtractedFinancialFact, evs: list[FactEvidence]) -> ExtractedFactOut:
    return ExtractedFactOut(
        id=fact.id,
        document_id=fact.document_id,
        version_id=fact.version_id,
        doc_type=fact.doc_type,
        financial_year=fact.financial_year,
        field_key=fact.field_key,
        raw_value=fact.raw_value,
        normalized_amount=float(fact.normalized_amount) if fact.normalized_amount is not None else None,
        normalized_amount_paise=fact.normalized_amount_paise,
        normalized_text=fact.normalized_text,
        normalized_date=fact.normalized_date,
        currency=fact.currency,
        extraction_method=fact.extraction_method,
        parser_version=fact.parser_version,
        validation_status=fact.validation_status,
        validation_note=fact.validation_note,
        confirmation_status=fact.confirmation_status,
        user_corrected_value=fact.user_corrected_value,
        confidence=fact.confidence,
        created_at=fact.created_at,
        updated_at=fact.updated_at,
        evidence=[FactEvidenceOut.model_validate(e) for e in evs],
    )


@router.get("/config")
async def documents_config(user: UserDep) -> dict[str, object]:
    s = get_settings()
    return {
        "real_uploads_enabled": s.docs_real_uploads_enabled,
        "ocr_backend": s.document_ocr_backend,
        "external_llm_enabled": s.document_external_llm_enabled,
        "max_pdf_bytes": MAX_PDF_BYTES,
        "allowed_extensions": [".pdf", ".csv", ".txt", ".md", ".json"],
    }


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    session: SessionDep,
    redis: RedisDep,
    user: UserDep,
    file: UploadFile = File(...),
) -> DocumentUploadResponse:
    s = get_settings()
    if not s.docs_real_uploads_enabled:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Real document uploads are temporarily disabled until live integration and security verification pass.",
        )
    await _enforce_upload_rl(redis, user.id)
    data = await file.read(MAX_PDF_BYTES + 1)
    try:
        doc, job, is_dup = await service.ingest_document(
            session,
            user_id=user.id,
            filename=file.filename or "upload.bin",
            content_type=file.content_type,
            data=data,
        )
    except DocumentValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None

    queued = False
    try:
        await asyncio.to_thread(_dispatch_doc_job, str(doc.id), str(user.id), str(job.id))
        queued = True
        msg = "Document uploaded and queued for background processing."
    except Exception:
        msg = "Document stored encrypted, but background worker queue is unavailable. Retry processing later."

    return DocumentUploadResponse(
        document=DocumentSummaryOut.model_validate(doc),
        duplicate_detected=is_dup,
        job_id=job.id,
        queued=queued,
        message=msg,
    )


@router.get("", response_model=list[DocumentSummaryOut])
async def list_documents(
    session: SessionDep,
    user: UserDep,
    doc_type: Annotated[str | None, Query(max_length=40)] = None,
    financial_year: Annotated[str | None, Query(max_length=16)] = None,
    status_filter: Annotated[str | None, Query(max_length=24)] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[DocumentSummaryOut]:
    stmt = select(FinancialDocument).where(FinancialDocument.user_id == user.id)
    if doc_type:
        stmt = stmt.where(FinancialDocument.doc_type == doc_type)
    if financial_year:
        stmt = stmt.where(FinancialDocument.financial_year == financial_year)
    if status_filter:
        stmt = stmt.where(FinancialDocument.status == status_filter)
    if q:
        stmt = stmt.where(FinancialDocument.original_filename.ilike(f"%{q.strip()}%"))
    stmt = stmt.order_by(FinancialDocument.created_at.desc()).limit(limit).offset(offset)
    rows = (await session.execute(stmt)).scalars().all()
    return [DocumentSummaryOut.model_validate(r) for r in rows]


@router.get("/reconciliation", response_model=list[ReconciliationFindingOut])
async def list_reconciliation_findings(
    session: SessionDep,
    user: UserDep,
    financial_year: Annotated[str | None, Query(max_length=16)] = None,
) -> list[ReconciliationFindingOut]:
    stmt = select(ReconciliationFinding).where(ReconciliationFinding.user_id == user.id)
    if financial_year:
        stmt = stmt.where(ReconciliationFinding.financial_year == financial_year)
    stmt = stmt.order_by(ReconciliationFinding.created_at.desc())
    rows = (await session.execute(stmt)).scalars().all()
    return [ReconciliationFindingOut.model_validate(r) for r in rows]


@router.post("/reconciliation/{finding_id}", response_model=ReconciliationFindingOut)
async def update_reconciliation_finding(
    finding_id: uuid.UUID,
    req: FindingResolveRequest,
    session: SessionDep,
    user: UserDep,
) -> ReconciliationFindingOut:
    try:
        row = await service.resolve_finding(session, user_id=user.id, finding_id=finding_id, req=req)
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reconciliation finding not found") from None
    return ReconciliationFindingOut.model_validate(row)


@router.post("/retrieve", response_model=list[RetrievalHit])
async def retrieve_documents(
    req: DocumentRetrievalRequest,
    session: SessionDep,
    user: UserDep,
) -> list[RetrievalHit]:
    return await service.retrieve_evidence_chunks(
        session,
        user_id=user.id,
        query=req.query,
        doc_type=req.doc_type,
        financial_year=req.financial_year,
        top_k=req.top_k,
    )


@router.get("/{document_id}", response_model=DocumentDetailOut)
async def get_document_detail(
    document_id: uuid.UUID,
    session: SessionDep,
    user: UserDep,
) -> DocumentDetailOut:
    doc = (
        await session.execute(
            select(FinancialDocument).where(FinancialDocument.id == document_id, FinancialDocument.user_id == user.id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")

    pages = (
        await session.execute(
            select(DocumentPage)
            .where(DocumentPage.document_id == doc.id, DocumentPage.user_id == user.id)
            .order_by(DocumentPage.page_number.asc())
        )
    ).scalars().all()
    facts = (
        await session.execute(
            select(ExtractedFinancialFact)
            .where(ExtractedFinancialFact.document_id == doc.id, ExtractedFinancialFact.user_id == user.id)
            .order_by(ExtractedFinancialFact.field_key.asc())
        )
    ).scalars().all()
    ev_rows = (
        await session.execute(
            select(FactEvidence).where(
                FactEvidence.user_id == user.id,
                FactEvidence.fact_id.in_([f.id for f in facts]) if facts else False,
            )
        )
    ).scalars().all()
    ev_by_fact: dict[uuid.UUID, list[FactEvidence]] = {}
    for ev in ev_rows:
        ev_by_fact.setdefault(ev.fact_id, []).append(ev)

    findings = (
        await session.execute(
            select(ReconciliationFinding).where(ReconciliationFinding.user_id == user.id)
        )
    ).scalars().all()
    doc_findings = [f for f in findings if str(doc.id) in (f.referenced_doc_ids or [])]

    base = DocumentSummaryOut.model_validate(doc).model_dump()
    return DocumentDetailOut(
        **base,
        sha256_hash=doc.sha256_hash,
        parser_used=doc.parser_used,
        parser_version=doc.parser_version,
        warnings=doc.warnings_json or [],
        pages=[
            {
                "page_number": p.page_number,
                "text": p.text_content,
                "tables": p.tables_json or [],
                "has_images": p.has_images,
                "rotation_degrees": p.rotation_degrees,
                "is_scanned": p.is_scanned,
            }
            for p in pages
        ],
        facts=[_fact_to_out(f, ev_by_fact.get(f.id, [])) for f in facts],
        findings=[ReconciliationFindingOut.model_validate(f) for f in doc_findings],
    )


@router.get("/{document_id}/status")
async def get_document_status(document_id: uuid.UUID, session: SessionDep, user: UserDep) -> dict[str, object]:
    doc = (
        await session.execute(
            select(FinancialDocument).where(FinancialDocument.id == document_id, FinancialDocument.user_id == user.id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return {
        "id": str(doc.id),
        "status": doc.status,
        "ocr_status": doc.ocr_status,
        "doc_type": doc.doc_type,
        "financial_year": doc.financial_year,
        "error_message": doc.error_message,
        "updated_at": doc.updated_at.isoformat(),
    }


@router.post("/{document_id}/metadata", response_model=DocumentSummaryOut)
async def update_document_metadata(
    document_id: uuid.UUID,
    req: DocumentMetadataUpdate,
    session: SessionDep,
    user: UserDep,
) -> DocumentSummaryOut:
    doc = (
        await session.execute(
            select(FinancialDocument).where(FinancialDocument.id == document_id, FinancialDocument.user_id == user.id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    if req.doc_type is not None:
        doc.doc_type = req.doc_type
        doc.needs_type_confirmation = False
    if req.financial_year is not None:
        doc.financial_year = req.financial_year
    await session.commit()
    await service.recompute_user_reconciliation(session, user_id=user.id)
    return DocumentSummaryOut.model_validate(doc)


@router.post("/{document_id}/facts/{fact_id}/review", response_model=ExtractedFactOut)
async def review_extracted_fact(
    document_id: uuid.UUID,
    fact_id: uuid.UUID,
    req: FactReviewRequest,
    session: SessionDep,
    user: UserDep,
) -> ExtractedFactOut:
    try:
        fact = await service.review_fact(session, user_id=user.id, fact_id=fact_id, review=req)
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Extracted fact not found") from None
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    if fact.document_id != document_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Extracted fact not found on this document")
    evs = (
        await session.execute(
            select(FactEvidence).where(FactEvidence.fact_id == fact.id, FactEvidence.user_id == user.id)
        )
    ).scalars().all()
    return _fact_to_out(fact, list(evs))


@router.post("/{document_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_document(document_id: uuid.UUID, session: SessionDep, user: UserDep) -> dict[str, object]:
    doc = (
        await session.execute(
            select(FinancialDocument).where(FinancialDocument.id == document_id, FinancialDocument.user_id == user.id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    job = ExtractionJob(document_id=doc.id, user_id=user.id, status="QUEUED", attempt_count=0)
    doc.status = "QUEUED"
    session.add(job)
    await session.commit()
    try:
        await asyncio.to_thread(_dispatch_doc_job, str(doc.id), str(user.id), str(job.id))
        queued = True
    except Exception:
        queued = False
    return {"document_id": str(doc.id), "job_id": str(job.id), "status": doc.status, "queued": queued}


@router.post("/{document_id}/cancel")
async def cancel_document_processing(document_id: uuid.UUID, session: SessionDep, user: UserDep) -> dict[str, str]:
    doc = (
        await session.execute(
            select(FinancialDocument).where(FinancialDocument.id == document_id, FinancialDocument.user_id == user.id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    if doc.status in ("UPLOADED", "QUEUED", "PROCESSING"):
        doc.status = "CANCELLED"
        await session.commit()
    return {"id": str(doc.id), "status": doc.status}


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: uuid.UUID, session: SessionDep, user: UserDep) -> None:
    deleted = await service.delete_document_completely(
        session, user_id=user.id, document_id=document_id, storage=get_document_storage()
    )
    if not deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
