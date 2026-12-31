"""service.py — Tenant-scoped orchestration for document ingestion, processing, review, reconciliation & retrieval."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.audit import record_audit
from backend.database import (
    DocumentChunk,
    DocumentPage,
    DocumentVersion,
    ExtractedFinancialFact,
    ExtractionJob,
    FactEvidence,
    FinancialDocument,
    FinancialProfile,
    ReconciliationFinding,
    Transaction,
)
from backend.documents.classifier import classify_document
from backend.documents.extractor import extract_structured_facts, parse_indian_amount
from backend.documents.parsers import parse_document_bytes
from backend.documents.reconciler import DocSnapshot, reconcile_documents
from backend.documents.retrieval import chunk_parsed_document, rank_chunks_lexical
from backend.documents.schemas import FactReviewRequest, FindingResolveRequest, RetrievalHit
from backend.documents.storage import DocumentStorage, get_document_storage
from backend.documents.validation import detect_prompt_injection, validate_upload
from backend.logging_util import redact_sensitive
from backend.money import to_paise
from backend.settings import get_settings

log = logging.getLogger("finmind.docs.service")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _doc_extension(filename: str) -> str:
    idx = filename.rfind(".")
    return filename[idx:].lower() if idx >= 0 else ""


async def ingest_document(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    filename: str,
    content_type: str | None,
    data: bytes,
    is_synthetic_demo: bool = False,
    storage: DocumentStorage | None = None,
) -> tuple[FinancialDocument, ExtractionJob, bool]:
    """Validate, encrypt, persist, and create a processing job. Never mutates existing docs."""
    validated = validate_upload(filename=filename, content_type=content_type, data=data)
    store = storage or get_document_storage()

    # Tenant-scoped SHA-256 duplicate check (never reveals another user's document!)
    existing = (
        await session.execute(
            select(FinancialDocument)
            .where(FinancialDocument.user_id == user_id, FinancialDocument.sha256_hash == validated.sha256_hash)
            .order_by(FinancialDocument.created_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()

    storage_key = store.put_encrypted(user_id=user_id, plaintext_bytes=data)
    doc_id = uuid.uuid4()
    ver_id = uuid.uuid4()
    job_id = uuid.uuid4()

    doc = FinancialDocument(
        id=doc_id,
        user_id=user_id,
        original_filename=validated.safe_filename,
        mime_type=validated.mime_type,
        size_bytes=validated.size_bytes,
        sha256_hash=validated.sha256_hash,
        storage_key=storage_key,
        status="UPLOADED",
        ocr_status="not_required",
        is_synthetic_demo=is_synthetic_demo,
        duplicate_of_id=existing.id if existing is not None else None,
        warnings_json=[f"Active PDF token noted: {f}" for f in validated.active_content_flags] or None,
    )
    ver = DocumentVersion(
        id=ver_id,
        document_id=doc_id,
        user_id=user_id,
        version_number=1,
        sha256_hash=validated.sha256_hash,
        storage_key=storage_key,
    )
    job = ExtractionJob(
        id=job_id,
        document_id=doc_id,
        user_id=user_id,
        status="QUEUED",
        attempt_count=0,
    )
    session.add_all([doc, ver, job])
    doc.status = "QUEUED"
    await session.commit()
    await record_audit(
        session,
        action="document.upload",
        resource_type="financial_document",
        resource_id=str(doc_id),
        outcome="succeeded",
        actor_user_id=user_id,
        metadata={"mime_type": validated.mime_type, "size_bytes": validated.size_bytes, "duplicate": existing is not None},
    )
    return doc, job, existing is not None


async def process_document_by_id(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    user_id: uuid.UUID,
    job_id: uuid.UUID | None = None,
    storage: DocumentStorage | None = None,
    embed_fn: Any = None,
) -> FinancialDocument:
    """Idempotent end-to-end processing: decrypt -> parse -> classify -> extract -> chunk -> reconcile."""
    doc = (
        await session.execute(
            select(FinancialDocument).where(FinancialDocument.id == document_id, FinancialDocument.user_id == user_id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise LookupError("Document not found")

    if doc.status == "CANCELLED":
        return doc

    job = None
    if job_id is not None:
        job = (
            await session.execute(
                select(ExtractionJob).where(ExtractionJob.id == job_id, ExtractionJob.user_id == user_id)
            )
        ).scalar_one_or_none()

    doc.status = "PROCESSING"
    doc.error_message = None
    if job:
        job.status = "PROCESSING"
        job.attempt_count += 1
        job.started_at = _utc_now()
    await session.commit()

    store = storage or get_document_storage()
    settings = get_settings()

    try:
        raw_bytes = store.get_decrypted(doc.storage_key)
        ext = _doc_extension(doc.original_filename)
        parsed = parse_document_bytes(raw_bytes, extension=ext, ocr_backend=settings.document_ocr_backend)

        ver = (
            await session.execute(
                select(DocumentVersion)
                .where(DocumentVersion.document_id == doc.id, DocumentVersion.user_id == user_id)
                .order_by(DocumentVersion.version_number.desc())
                .limit(1)
            )
        ).scalar_one()
        ver.parser_used = parsed.parser_used
        ver.parser_version = parsed.parser_version

        doc.page_count = parsed.page_count
        doc.parser_used = parsed.parser_used
        doc.parser_version = parsed.parser_version
        doc.ocr_status = parsed.ocr_status

        if parsed.is_corrupted or parsed.is_encrypted:
            doc.status = "FAILED"
            doc.warnings_json = parsed.parse_warnings
            doc.error_message = (parsed.parse_warnings[0] if parsed.parse_warnings else "Document could not be parsed.")[:400]
            if job:
                job.status = "FAILED"
                job.error_message = doc.error_message
                job.completed_at = _utc_now()
            await session.commit()
            return doc

        cls_res = classify_document(doc.original_filename, parsed, extension=ext)
        doc.doc_type = cls_res.doc_type
        doc.classification_confidence = cls_res.confidence
        doc.needs_type_confirmation = cls_res.needs_confirmation

        fy, fact_drafts, extract_warnings = extract_structured_facts(parsed, doc_type=cls_res.doc_type)
        doc.financial_year = fy
        injection_hits = detect_prompt_injection(parsed.full_text)
        doc.has_injection_warning = bool(injection_hits)
        all_warnings = [*parsed.parse_warnings, *extract_warnings]
        if injection_hits:
            all_warnings.append("Untrusted prompt-injection pattern detected in document content (neutralized as data).")
        doc.warnings_json = all_warnings or None

        # Guard against concurrent cancel/delete race while parsing ran
        fresh_state = (
            await session.execute(
                select(FinancialDocument.status).where(
                    FinancialDocument.id == doc.id, FinancialDocument.user_id == user_id
                )
            )
        ).scalar_one_or_none()
        if fresh_state is None or fresh_state == "CANCELLED":
            await session.rollback()
            return doc

        # Idempotent replacement of derived rows for this version (preserves confirmed/corrected facts!)
        await session.execute(
            delete(DocumentPage).where(DocumentPage.version_id == ver.id, DocumentPage.user_id == user_id)
        )
        await session.execute(
            delete(DocumentChunk).where(DocumentChunk.version_id == ver.id, DocumentChunk.user_id == user_id)
        )
        await session.execute(
            delete(ExtractedFinancialFact).where(
                ExtractedFinancialFact.version_id == ver.id,
                ExtractedFinancialFact.user_id == user_id,
                ExtractedFinancialFact.confirmation_status == "unreviewed",
            )
        )

        # Persist pages
        for p in parsed.pages:
            session.add(
                DocumentPage(
                    document_id=doc.id,
                    version_id=ver.id,
                    user_id=user_id,
                    page_number=p.page_number,
                    text_content=p.text,
                    tables_json=[t.model_dump() for t in p.tables] or None,
                    has_images=p.has_images,
                    rotation_degrees=p.rotation_degrees,
                    is_scanned=p.is_scanned,
                )
            )

        # Persist extracted facts & evidence spans (never auto-confirm!)
        existing_reviewed_keys = set(
            (
                await session.execute(
                    select(ExtractedFinancialFact.field_key).where(
                        ExtractedFinancialFact.version_id == ver.id,
                        ExtractedFinancialFact.user_id == user_id,
                        ExtractedFinancialFact.confirmation_status != "unreviewed",
                    )
                )
            ).scalars().all()
        )
        for fd in fact_drafts:
            if fd.field_key in existing_reviewed_keys:
                continue
            fact_id = uuid.uuid4()
            session.add(
                ExtractedFinancialFact(
                    id=fact_id,
                    document_id=doc.id,
                    version_id=ver.id,
                    user_id=user_id,
                    doc_type=fd.doc_type,
                    financial_year=fd.financial_year,
                    field_key=fd.field_key,
                    raw_value=fd.raw_value[:300],
                    normalized_amount=fd.normalized_amount,
                    normalized_amount_paise=fd.normalized_amount_paise,
                    normalized_text=fd.normalized_text[:300] if fd.normalized_text else None,
                    normalized_date=fd.normalized_date,
                    currency=fd.currency,
                    extraction_method=fd.extraction_method,
                    parser_version=fd.parser_version,
                    validation_status=fd.validation_status,
                    validation_note=fd.validation_note[:400] if fd.validation_note else None,
                    confirmation_status="unreviewed",
                    confidence=fd.confidence,
                )
            )
            session.add(
                FactEvidence(
                    fact_id=fact_id,
                    user_id=user_id,
                    page_number=fd.evidence.page_number,
                    quote=fd.evidence.quote[:500],
                    table_row=fd.evidence.table_row,
                    table_col=fd.evidence.table_col,
                    char_start=fd.evidence.char_start,
                    char_end=fd.evidence.char_end,
                )
            )

        # Persist deduplicated table-preserving chunks
        chunk_drafts = chunk_parsed_document(parsed, doc_type=cls_res.doc_type, financial_year=fy)
        embeddings: list[list[float] | None] = [None] * len(chunk_drafts)
        if embed_fn is not None and chunk_drafts:
            try:
                embeddings = embed_fn([c.text for c in chunk_drafts])
            except Exception:
                log.warning("Document chunk embedding failed; lexical/FTS fallback remains available")
        for cd, vec in zip(chunk_drafts, embeddings):
            session.add(
                DocumentChunk(
                    document_id=doc.id,
                    version_id=ver.id,
                    user_id=user_id,
                    chunk_index=cd.chunk_index,
                    page_number=cd.page_number,
                    section_type=cd.section_type,
                    doc_type=cd.doc_type,
                    financial_year=cd.financial_year,
                    text_content=cd.text,
                    content_hash=cd.content_hash,
                    has_injection_warning=cd.has_injection_warning,
                    embedding=vec,
                )
            )

        has_conflict = any(f.validation_status == "conflicting" for f in fact_drafts)
        needs_review = (
            cls_res.needs_confirmation
            or parsed.is_scanned
            or has_conflict
            or bool(injection_hits)
            or (cls_res.doc_type not in ("unsupported",) and len(fact_drafts) == 0)
        )
        doc.status = "REVIEW_REQUIRED" if needs_review else "COMPLETED"
        if job:
            job.status = doc.status
            job.completed_at = _utc_now()
        await session.commit()

        # Re-run tenant reconciliation across active documents
        await recompute_user_reconciliation(session, user_id=user_id)
        return doc
    except Exception as exc:
        await session.rollback()
        safe_msg = redact_sensitive(str(exc))[:350]
        log.error("Document processing failed for doc_id=%s", doc.id)
        doc_row = await session.get(FinancialDocument, document_id)
        if doc_row and doc_row.user_id == user_id:
            doc_row.status = "FAILED"
            doc_row.error_message = safe_msg
            if job_id is not None:
                job_row = await session.get(ExtractionJob, job_id)
                if job_row and job_row.user_id == user_id:
                    job_row.status = "FAILED"
                    job_row.error_message = safe_msg
                    job_row.completed_at = _utc_now()
            await session.commit()
            return doc_row
        raise


async def recompute_user_reconciliation(session: AsyncSession, *, user_id: uuid.UUID) -> list[ReconciliationFinding]:
    """Recompute open evidence-driven reconciliation findings strictly for `user_id`."""
    docs = (
        await session.execute(select(FinancialDocument).where(FinancialDocument.user_id == user_id))
    ).scalars().all()
    all_facts = (
        await session.execute(select(ExtractedFinancialFact).where(ExtractedFinancialFact.user_id == user_id))
    ).scalars().all()
    ev_rows = (
        await session.execute(select(FactEvidence).where(FactEvidence.user_id == user_id))
    ).scalars().all()
    ev_by_fact: dict[uuid.UUID, str] = {}
    for ev in ev_rows:
        ev_by_fact.setdefault(ev.fact_id, ev.quote)

    facts_by_doc: dict[uuid.UUID, list[dict]] = {}
    for f in all_facts:
        facts_by_doc.setdefault(f.document_id, []).append(
            {
                "id": str(f.id),
                "field_key": f.field_key,
                "normalized_amount": f.normalized_amount,
                "normalized_text": f.user_corrected_value or f.normalized_text,
                "validation_status": f.validation_status,
                "evidence_quote": ev_by_fact.get(f.id, ""),
            }
        )

    snapshots = [
        DocSnapshot(
            doc_id=str(d.id),
            title=d.original_filename,
            doc_type=d.doc_type,
            financial_year=d.financial_year,
            sha256_hash=d.sha256_hash,
            is_duplicate=d.duplicate_of_id is not None,
            facts=facts_by_doc.get(d.id, []),
        )
        for d in docs
    ]

    salary_rows = (
        await session.execute(
            select(Transaction.amount).where(
                Transaction.user_id == user_id,
                Transaction.transaction_type == "income",
                Transaction.category == "Salary",
            )
        )
    ).scalars().all()
    drafts = reconcile_documents(snapshots, ledger_salary_credits=[Decimal(str(a)) for a in salary_rows])

    # Replace only OPEN findings so user-resolved/dismissed audit decisions persist
    await session.execute(
        delete(ReconciliationFinding).where(
            ReconciliationFinding.user_id == user_id,
            ReconciliationFinding.resolution_status == "open",
        )
    )
    created: list[ReconciliationFinding] = []
    for dr in drafts:
        row = ReconciliationFinding(
            user_id=user_id,
            finding_type=dr.finding_type,
            severity=dr.severity,
            field_key=dr.field_key,
            financial_year=dr.financial_year,
            computed_difference=dr.computed_difference,
            currency=dr.currency,
            explanation=dr.explanation,
            suggested_action=dr.suggested_action,
            resolution_status="open",
            referenced_fact_ids=dr.referenced_fact_ids,
            referenced_doc_ids=dr.referenced_doc_ids,
            evidence_quotes=dr.evidence_quotes,
        )
        session.add(row)
        created.append(row)
    await session.commit()
    return created


async def review_fact(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    fact_id: uuid.UUID,
    review: FactReviewRequest,
) -> ExtractedFinancialFact:
    fact = (
        await session.execute(
            select(ExtractedFinancialFact).where(ExtractedFinancialFact.id == fact_id, ExtractedFinancialFact.user_id == user_id)
        )
    ).scalar_one_or_none()
    if fact is None:
        raise LookupError("Extracted fact not found")

    if review.action == "confirm":
        fact.confirmation_status = "confirmed"
        fact.validation_status = "confirmed"
    elif review.action == "reject":
        fact.confirmation_status = "rejected"
        fact.validation_status = "rejected"
    elif review.action == "correct":
        if not review.corrected_value:
            raise ValueError("corrected_value is required when action='correct'.")
        fact.confirmation_status = "corrected"
        fact.validation_status = "confirmed"
        fact.user_corrected_value = review.corrected_value
        amt = parse_indian_amount(review.corrected_value)
        if amt is not None:
            fact.normalized_amount = amt
            fact.normalized_amount_paise = to_paise(amt)
        else:
            fact.normalized_text = review.corrected_value
    if review.note:
        fact.validation_note = review.note[:400]

    # Update confirmed financial profile snapshot for Phase 3 tax engine consumption
    if fact.financial_year and fact.confirmation_status in ("confirmed", "corrected"):
        prof = (
            await session.execute(
                select(FinancialProfile).where(
                    FinancialProfile.user_id == user_id,
                    FinancialProfile.financial_year == fact.financial_year,
                )
            )
        ).scalar_one_or_none()
        payload = dict(prof.confirmed_facts_json) if prof else {}
        payload[fact.field_key] = {
            "fact_id": str(fact.id),
            "document_id": str(fact.document_id),
            "value": str(fact.normalized_amount) if fact.normalized_amount is not None else (fact.user_corrected_value or fact.normalized_text),
            "paise": fact.normalized_amount_paise,
            "currency": fact.currency,
            "confirmation_status": fact.confirmation_status,
        }
        if prof is None:
            session.add(FinancialProfile(user_id=user_id, financial_year=fact.financial_year, confirmed_facts_json=payload))
        else:
            prof.confirmed_facts_json = payload

    await session.commit()
    await record_audit(
        session,
        action=f"document.fact.{review.action}",
        resource_type="extracted_financial_fact",
        resource_id=str(fact.id),
        outcome="succeeded",
        actor_user_id=user_id,
        metadata={"field_key": fact.field_key},
    )
    await recompute_user_reconciliation(session, user_id=user_id)
    return fact


async def delete_document_completely(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    storage: DocumentStorage | None = None,
) -> bool:
    doc = (
        await session.execute(
            select(FinancialDocument).where(FinancialDocument.id == document_id, FinancialDocument.user_id == user_id)
        )
    ).scalar_one_or_none()
    if doc is None:
        return False
    storage_key = doc.storage_key
    await session.delete(doc)
    await session.commit()
    (storage or get_document_storage()).delete(storage_key)
    await record_audit(
        session,
        action="document.delete",
        resource_type="financial_document",
        resource_id=str(document_id),
        outcome="succeeded",
        actor_user_id=user_id,
    )
    await recompute_user_reconciliation(session, user_id=user_id)
    return True


async def retrieve_evidence_chunks(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    query: str,
    doc_type: str | None = None,
    financial_year: str | None = None,
    top_k: int = 6,
) -> list[RetrievalHit]:
    """Stable retrieval interface for Phase 4 Unified AI Agent (tenant-isolated, metadata-filtered, active latest version only)."""
    latest_ver_sq = (
        select(
            DocumentVersion.document_id,
            func.max(DocumentVersion.version_number).label("max_ver"),
        )
        .where(DocumentVersion.user_id == user_id)
        .group_by(DocumentVersion.document_id)
        .subquery()
    )
    q = (
        select(DocumentChunk, FinancialDocument.original_filename)
        .join(FinancialDocument, DocumentChunk.document_id == FinancialDocument.id)
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(
            latest_ver_sq,
            (latest_ver_sq.c.document_id == DocumentVersion.document_id)
            & (latest_ver_sq.c.max_ver == DocumentVersion.version_number),
        )
        .where(
            DocumentChunk.user_id == user_id,
            FinancialDocument.user_id == user_id,
            FinancialDocument.status.notin_(("CANCELLED", "FAILED")),
        )
    )
    if doc_type:
        q = q.where(DocumentChunk.doc_type == doc_type)
    if financial_year:
        q = q.where(DocumentChunk.financial_year == financial_year)
    rows = (await session.execute(q.limit(500))).all()
    candidates = [
        RetrievalHit(
            chunk_id=str(chunk.id),
            document_id=str(chunk.document_id),
            doc_title=title,
            doc_type=chunk.doc_type,  # type: ignore[arg-type]
            financial_year=chunk.financial_year,
            page_number=chunk.page_number,
            section_type=chunk.section_type,
            text=chunk.text_content,
            score=0.0,
            retrieval_mode="keyword",
            has_injection_warning=chunk.has_injection_warning,
        )
        for chunk, title in rows
    ]
    return rank_chunks_lexical(query, candidates, doc_type=doc_type, financial_year=financial_year, top_k=top_k)  # type: ignore[arg-type]


async def resolve_finding(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    finding_id: uuid.UUID,
    req: FindingResolveRequest,
) -> ReconciliationFinding:
    row = (
        await session.execute(
            select(ReconciliationFinding).where(ReconciliationFinding.id == finding_id, ReconciliationFinding.user_id == user_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise LookupError("Reconciliation finding not found")
    row.resolution_status = req.resolution_status
    row.resolution_note = req.note
    await session.commit()
    return row
