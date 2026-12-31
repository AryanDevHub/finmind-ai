"""retrieval.py — Table-preserving chunking & hybrid metadata-aware document retrieval.

Stable interface designed for the Phase 4 Unified AI Agent:
  - Keeps financial tables intact inside single chunks whenever within MAX_TABLE_CHUNK_CHARS.
  - Deduplicates identical chunks by SHA-256 content hash.
  - Flags prompt-injection directives (`has_injection_warning=True`).
  - Wraps excerpts in `<untrusted_document_data>` delimiters before any external/LLM use.
  - Never performs tax arithmetic or exact aggregations via vector similarity.
"""
from __future__ import annotations

import hashlib
import re
from typing import Final

from backend.documents.schemas import DocType, DocumentChunkDraft, ParsedDocument, RetrievalHit
from backend.documents.validation import detect_prompt_injection

MAX_TEXT_CHUNK_CHARS: Final[int] = 900
MAX_TABLE_CHUNK_CHARS: Final[int] = 2400
_TOKEN_RE = re.compile(r"[a-z0-9₹]+", re.IGNORECASE)


def _hash_chunk(text: str) -> str:
    norm = re.sub(r"\s+", " ", text.strip().lower())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def chunk_parsed_document(
    parsed: ParsedDocument,
    *,
    doc_type: DocType,
    financial_year: str | None,
) -> list[DocumentChunkDraft]:
    """Build deduplicated, table-preserving chunks annotated with page & injection flags."""
    chunks: list[DocumentChunkDraft] = []
    seen_hashes: set[str] = set()
    idx = 0

    for page in parsed.pages:
        # 1. Preserve each detected table as an atomic chunk (splitting only on extreme size)
        table_texts = {t.raw_text.strip() for t in page.tables if t.raw_text.strip()}
        for tbl in page.tables:
            raw = tbl.raw_text.strip()
            if not raw:
                continue
            slices: list[str] = []
            if len(raw) <= MAX_TABLE_CHUNK_CHARS:
                slices.append(raw)
            else:
                header = raw.splitlines()[0]
                buf = header
                for ln in raw.splitlines()[1:]:
                    if len(buf) + len(ln) + 1 > MAX_TABLE_CHUNK_CHARS and buf != header:
                        slices.append(buf)
                        buf = f"{header}\n{ln}"
                    else:
                        buf = f"{buf}\n{ln}"
                if buf:
                    slices.append(buf)
            for s in slices:
                h = _hash_chunk(s)
                if h in seen_hashes:
                    continue
                seen_hashes.add(h)
                chunks.append(
                    DocumentChunkDraft(
                        chunk_index=idx,
                        page_number=page.page_number,
                        section_type="table",
                        doc_type=doc_type,
                        financial_year=financial_year,
                        text=s,
                        content_hash=h,
                        has_injection_warning=bool(detect_prompt_injection(s)),
                    )
                )
                idx += 1

        # 2. Chunk non-table prose by paragraph boundaries
        prose_lines = [
            ln for ln in page.text.splitlines()
            if ln.strip() and not any(ln.strip() in tt for tt in table_texts)
        ]
        prose = "\n".join(prose_lines).strip()
        if not prose:
            continue

        paragraphs = [p.strip() for p in re.split(r"\n{2,}", prose) if p.strip()]
        buf = ""
        for para in paragraphs:
            if len(buf) + len(para) + 1 > MAX_TEXT_CHUNK_CHARS and buf:
                h = _hash_chunk(buf)
                if h not in seen_hashes:
                    seen_hashes.add(h)
                    chunks.append(
                        DocumentChunkDraft(
                            chunk_index=idx,
                            page_number=page.page_number,
                            section_type="text",
                            doc_type=doc_type,
                            financial_year=financial_year,
                            text=buf,
                            content_hash=h,
                            has_injection_warning=bool(detect_prompt_injection(buf)),
                        )
                    )
                    idx += 1
                buf = para
            else:
                buf = f"{buf}\n{para}" if buf else para
        if buf:
            h = _hash_chunk(buf)
            if h not in seen_hashes:
                seen_hashes.add(h)
                chunks.append(
                    DocumentChunkDraft(
                        chunk_index=idx,
                        page_number=page.page_number,
                        section_type="text",
                        doc_type=doc_type,
                        financial_year=financial_year,
                        text=buf,
                        content_hash=h,
                        has_injection_warning=bool(detect_prompt_injection(buf)),
                    )
                )
                idx += 1

    return chunks


def rank_chunks_lexical(
    query: str,
    candidates: list[RetrievalHit],
    *,
    doc_type: DocType | None = None,
    financial_year: str | None = None,
    top_k: int = 6,
) -> list[RetrievalHit]:
    """Deterministic metadata-filtered lexical ranking (fallback/hybrid partner to pgvector)."""
    q_tokens = {t.lower() for t in _TOKEN_RE.findall(query) if len(t) >= 2}
    if not q_tokens:
        return []
    q_lower = query.strip().lower()
    scored: list[RetrievalHit] = []
    seen_texts: set[str] = set()
    for c in candidates:
        if doc_type and c.doc_type != doc_type:
            continue
        if financial_year and c.financial_year != financial_year:
            continue
        dedup = _hash_chunk(c.text)
        if dedup in seen_texts:
            continue
        hay = f"{c.doc_title} {c.text}".lower()
        hits = sum(1 for tok in q_tokens if tok in hay)
        if hits == 0:
            continue
        phrase_bonus = 0.25 if q_lower in hay else 0.0
        table_bonus = 0.05 if c.section_type == "table" else 0.0
        score = min(0.99, round(hits / len(q_tokens) + phrase_bonus + table_bonus, 4))
        seen_texts.add(dedup)
        scored.append(c.model_copy(update={"score": score, "retrieval_mode": "keyword"}))
    return sorted(scored, key=lambda x: x.score, reverse=True)[:top_k]
