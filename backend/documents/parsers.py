"""parsers.py — Tiered document parser with real zero-dependency PDF/CSV/TXT/JSON extraction.

Design:
  1. Optional `pypdf` / `pdfplumber` fast-path if installed in the runtime.
  2. Built-in pure-Python PDF content-stream parser (`zlib` FlateDecode, BT/ET Tj/TJ,
     octal/hex/UTF-16BE decoding, page counting, /Encrypt, /Rotate, image-only scan detection).
  3. Honest OCR interface: never fakes OCR when PaddleOCR/Docling/Tesseract are absent.
  4. Layout-preserving CSV, TXT, MD, and JSON parsing.
"""
from __future__ import annotations

import csv
import importlib.util
import io
import json
import re
import time
import zlib
from typing import Any

from backend.documents import PARSER_VERSION
from backend.documents.ocr import get_ocr_adapter
from backend.documents.schemas import OCRStatus, ParsedDocument, ParsedPage, ParsedTable
from backend.documents.validation import MAX_PDF_PAGES, scan_pdf_active_content

_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\n?endstream", re.DOTALL)
_OBJ_RE = re.compile(rb"(\d+)\s+\d+\s+obj\b(.*?)endobj", re.DOTALL)
_BT_ET_RE = re.compile(rb"BT\b(.*?)ET\b", re.DOTALL)
_STR_TOKEN_RE = re.compile(rb"\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>")
_OP_RE = re.compile(rb"(\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>|\[(?:\\.|[^\[\]])*\])\s*(Tj|TJ|'|\" )")
_SIMPLE_TJ_RE = re.compile(rb"(\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>)\s*(?:Tj|'|\" )")
_ARRAY_TJ_RE = re.compile(rb"\[(.*?)\]\s*TJ", re.DOTALL)
_TD_LINE_RE = re.compile(rb"(?:T\*|[-+]?\d+(?:\.\d+)?\s+[-+]?\d+(?:\.\d+)?\s+(?:Td|TD)|(?:[-+]?\d+(?:\.\d+)?\s+){6}Tm)")
_TABLE_SPLIT_RE = re.compile(r"\s{2,}|\t|\s*\|\s*")
_DECOMPRESSED_CAP = 12 * 1024 * 1024  # 12 MB zip-bomb defense


def _decode_pdf_literal(raw: bytes) -> str:
    """Decode a PDF literal string `(...)` handling escapes, octal sequences, and UTF-16BE BOM."""
    body = raw[1:-1]
    out = bytearray()
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        if ch == 0x5C and i + 1 < n:  # backslash escape
            nxt = body[i + 1]
            if nxt in b"nrtbf":
                out.extend({ord("n"): b"\n", ord("r"): b"\r", ord("t"): b"\t", ord("b"): b"\b", ord("f"): b"\f"}[nxt])
                i += 2
            elif nxt in (ord("("), ord(")"), 0x5C):
                out.append(nxt)
                i += 2
            elif 0x30 <= nxt <= 0x37:  # octal up to 3 digits
                j = i + 1
                while j < n and j < i + 4 and 0x30 <= body[j] <= 0x37:
                    j += 1
                out.append(int(body[i + 1 : j], 8) & 0xFF)
                i = j
            elif nxt in (0x0A, 0x0D):  # line continuation
                i += 2
                if nxt == 0x0D and i < n and body[i] == 0x0A:
                    i += 1
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1
    if out.startswith(b"\xfe\xff"):
        return out[2:].decode("utf-16-be", errors="replace")
    return out.decode("cp1252", errors="replace")


def _decode_pdf_hex(raw: bytes) -> str:
    hex_body = re.sub(rb"\s+", b"", raw[1:-1])
    if len(hex_body) % 2 == 1:
        hex_body += b"0"
    try:
        data = bytes.fromhex(hex_body.decode("ascii"))
    except ValueError:
        return ""
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", errors="replace")
    return data.decode("cp1252", errors="replace")


def _decode_token(tok: bytes) -> str:
    if tok.startswith(b"("):
        return _decode_pdf_literal(tok)
    if tok.startswith(b"<"):
        return _decode_pdf_hex(tok)
    return ""


def _extract_stream_text(stream: bytes) -> str:
    """Extract readable lines from one decoded PDF content stream."""
    lines: list[str] = []
    for bt_match in _BT_ET_RE.finditer(stream):
        block = bt_match.group(1)
        # Split into visual line chunks on Td/TD/T*/Tm operators
        segments = _TD_LINE_RE.split(block)
        for seg in segments:
            parts: list[str] = []
            # Walk arrays and single Tj literals in order
            pos = 0
            while pos < len(seg):
                m_arr = _ARRAY_TJ_RE.search(seg, pos)
                m_sim = _SIMPLE_TJ_RE.search(seg, pos)
                if m_arr and (not m_sim or m_arr.start() <= m_sim.start()):
                    for tok in _STR_TOKEN_RE.findall(m_arr.group(1)):
                        parts.append(_decode_token(tok))
                    pos = m_arr.end()
                elif m_sim:
                    parts.append(_decode_token(m_sim.group(1)))
                    pos = m_sim.end()
                else:
                    break
            text = "".join(parts).strip()
            if text:
                lines.append(text)
    return "\n".join(lines)


def _decompress_stream(raw_stream: bytes, header: bytes) -> bytes | None:
    if b"/FlateDecode" in header or b"/Fl" in header:
        try:
            decomp = zlib.decompressobj()
            out = decomp.decompress(raw_stream, _DECOMPRESSED_CAP + 1)
            if len(out) > _DECOMPRESSED_CAP:
                return None  # zip-bomb protection
            return out
        except zlib.error:
            return None
    return raw_stream


def _detect_tables_from_text(page_number: int, text: str) -> list[ParsedTable]:
    """Detect tabular blocks (pipe-delimited or multi-space/tab separated columns)."""
    tables: list[ParsedTable] = []
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    block: list[list[str]] = []
    raw_block: list[str] = []

    def flush() -> None:
        nonlocal block, raw_block
        if len(block) >= 2:
            headers = block[0]
            body = block[1:]
            tables.append(
                ParsedTable(
                    page_number=page_number,
                    headers=headers,
                    rows=body,
                    raw_text="\n".join(raw_block),
                )
            )
        block = []
        raw_block = []

    for ln in lines:
        if "|" in ln and ln.count("|") >= 2:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if all(re.fullmatch(r"[-:\s]+", c or "-") for c in cells):
                continue
            block.append(cells)
            raw_block.append(ln)
        elif "\t" in ln or len(_TABLE_SPLIT_RE.split(ln)) >= 3:
            cells = [c.strip() for c in _TABLE_SPLIT_RE.split(ln) if c.strip()]
            if len(cells) >= 3:
                if block and abs(len(cells) - len(block[0])) > 2:
                    flush()
                block.append(cells)
                raw_block.append(ln)
            else:
                flush()
        else:
            flush()
    flush()
    return tables


def _run_optional_ocr(data: bytes, ocr_backend: str = "none") -> tuple[OCRStatus, str | None, str | None]:
    """Delegate to pluggable OCR adapter; never fabricates OCR output when unavailable."""
    res = get_ocr_adapter(ocr_backend).extract_text(data)
    return res.status, res.text, res.error


def _parse_pdf_pdfplumber(data: bytes, start: float, active_flags: list[str], ocr_backend: str) -> ParsedDocument | None:
    """Primary coordinate-aware table & text extraction via pdfplumber (MIT), when installed."""
    if importlib.util.find_spec("pdfplumber") is None:
        return None
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            page_count = len(pdf.pages)
            if page_count > MAX_PDF_PAGES:
                return ParsedDocument(
                    parser_used="pdfplumber",
                    parser_version=PARSER_VERSION,
                    page_count=page_count,
                    pages=[],
                    full_text="",
                    parse_warnings=[f"PDF exceeds maximum supported page count ({MAX_PDF_PAGES})."],
                    duration_ms=round((time.perf_counter() - start) * 1000, 2),
                )
            pages: list[ParsedPage] = []
            for idx, pg in enumerate(pdf.pages, start=1):
                txt = (pg.extract_text() or "").strip()
                raw_tables = pg.extract_tables() or []
                tables: list[ParsedTable] = []
                for rt in raw_tables:
                    cleaned_rows = [[(c or "").strip() for c in r] for r in rt if any((c or "").strip() for c in r)]
                    if len(cleaned_rows) >= 2:
                        tables.append(
                            ParsedTable(
                                page_number=idx,
                                headers=cleaned_rows[0],
                                rows=cleaned_rows[1:],
                                raw_text="\n".join(" | ".join(r) for r in cleaned_rows),
                            )
                        )
                if not tables:
                    tables = _detect_tables_from_text(idx, txt)
                has_img = bool(getattr(pg, "images", None))
                rot = int(getattr(pg, "rotation", 0) or 0)
                pages.append(
                    ParsedPage(
                        page_number=idx,
                        text=txt,
                        tables=tables,
                        has_images=has_img,
                        rotation_degrees=rot,
                        is_scanned=len(txt) < 20 and has_img,
                    )
                )
        full_text = "\n\n".join(p.text for p in pages if p.text).strip()
        is_scanned = page_count > 0 and len(full_text) < 20 and any(p.has_images for p in pages)
        warnings: list[str] = []
        ocr_status: OCRStatus = "not_required"
        if is_scanned:
            ocr_status, ocr_txt, msg = _run_optional_ocr(data, ocr_backend=ocr_backend)
            if ocr_txt:
                full_text = ocr_txt
            if msg:
                warnings.append(msg)
        return ParsedDocument(
            parser_used="pdfplumber",
            parser_version=PARSER_VERSION,
            page_count=page_count,
            pages=pages,
            full_text=full_text,
            is_scanned=is_scanned,
            has_active_content=bool(active_flags),
            active_content_flags=active_flags,
            ocr_status=ocr_status,
            parse_warnings=warnings,
            duration_ms=round((time.perf_counter() - start) * 1000, 2),
        )
    except Exception:
        return None


def _parse_pdf_pypdf(data: bytes, start: float, active_flags: list[str], ocr_backend: str = "none") -> ParsedDocument | None:
    """Optional pypdf fast-path adapter (auto-activated only when pypdf is installed)."""
    if importlib.util.find_spec("pypdf") is None:
        return None
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            return ParsedDocument(
                parser_used="pypdf",
                parser_version=PARSER_VERSION,
                page_count=len(reader.pages) if hasattr(reader, "pages") else 0,
                pages=[],
                full_text="",
                is_encrypted=True,
                has_active_content=bool(active_flags),
                active_content_flags=active_flags,
                parse_warnings=["PDF is password-protected / encrypted."],
                duration_ms=round((time.perf_counter() - start) * 1000, 2),
            )
        page_count = len(reader.pages)
        warnings: list[str] = []
        if page_count > MAX_PDF_PAGES:
            return ParsedDocument(
                parser_used="pypdf",
                parser_version=PARSER_VERSION,
                page_count=page_count,
                pages=[],
                full_text="",
                is_corrupted=False,
                parse_warnings=[f"PDF exceeds maximum supported page count ({MAX_PDF_PAGES})."],
                duration_ms=round((time.perf_counter() - start) * 1000, 2),
            )
        pages: list[ParsedPage] = []
        for idx, p in enumerate(reader.pages, start=1):
            txt = (p.extract_text() or "").strip()
            rot = int(p.get("/Rotate", 0) or 0)
            has_img = "/XObject" in str(p.get("/Resources", ""))
            is_scan = len(txt) < 20 and has_img
            pages.append(
                ParsedPage(
                    page_number=idx,
                    text=txt,
                    tables=_detect_tables_from_text(idx, txt),
                    has_images=has_img,
                    rotation_degrees=rot,
                    is_scanned=is_scan,
                )
            )
        full_text = "\n\n".join(p.text for p in pages if p.text).strip()
        is_scanned = page_count > 0 and len(full_text) < 20 and any(p.has_images for p in pages)
        ocr_status: OCRStatus = "not_required"
        if is_scanned:
            ocr_status, ocr_txt, msg = _run_optional_ocr(data, ocr_backend=ocr_backend)
            if ocr_txt:
                full_text = ocr_txt
            if msg:
                warnings.append(msg)
        return ParsedDocument(
            parser_used="pypdf",
            parser_version=PARSER_VERSION,
            page_count=page_count,
            pages=pages,
            full_text=full_text,
            is_scanned=is_scanned,
            has_active_content=bool(active_flags),
            active_content_flags=active_flags,
            ocr_status=ocr_status,
            parse_warnings=warnings,
            duration_ms=round((time.perf_counter() - start) * 1000, 2),
        )
    except Exception:
        return None


def parse_pdf_bytes(
    data: bytes,
    *,
    ocr_backend: str = "none",
    require_mature_parser: bool = False,
) -> ParsedDocument:
    """Parse PDF bytes: pdfplumber (tables) -> pypdf -> optional synthetic fallback."""
    start = time.perf_counter()
    active_flags = scan_pdf_active_content(data)
    warnings: list[str] = []

    if not data[:1024].lstrip().startswith(b"%PDF-"):
        return ParsedDocument(
            parser_used="pdf-validator",
            parser_version=PARSER_VERSION,
            page_count=0,
            pages=[],
            full_text="",
            is_corrupted=True,
            parse_warnings=["Corrupted or invalid PDF header (missing %PDF-)."],
            duration_ms=round((time.perf_counter() - start) * 1000, 2),
        )

    if b"/Encrypt" in data:
        return ParsedDocument(
            parser_used="pdf-validator",
            parser_version=PARSER_VERSION,
            page_count=len(re.findall(rb"/Type\s*/Page\b(?!s)", data)),
            pages=[],
            full_text="",
            is_encrypted=True,
            has_active_content=bool(active_flags),
            active_content_flags=active_flags,
            parse_warnings=["PDF is password-protected (/Encrypt dictionary present)."],
            duration_ms=round((time.perf_counter() - start) * 1000, 2),
        )

    # Prefer mature maintained libraries: pdfplumber (tables + text), then pypdf
    plumber_res = _parse_pdf_pdfplumber(data, start, active_flags, ocr_backend)
    if plumber_res is not None:
        return plumber_res

    pypdf_res = _parse_pdf_pypdf(data, start, active_flags, ocr_backend)
    if pypdf_res is not None:
        return pypdf_res

    if require_mature_parser:
        return ParsedDocument(
            parser_used="unavailable",
            parser_version=PARSER_VERSION,
            page_count=0,
            pages=[],
            full_text="",
            is_corrupted=True,
            parse_warnings=["Mature PDF parser required (install 'pip install -r requirements-documents.txt': pypdf, pdfplumber)."],
            duration_ms=round((time.perf_counter() - start) * 1000, 2),
        )

    # Interim pure-Python fallback (trusted synthetic fixtures only — NOT general production PDFs)
    warnings.append("Using interim pure-Python fallback parser (install pypdf/pdfplumber for production PDFs).")
    objects = list(_OBJ_RE.finditer(data))
    if not objects and b"%%EOF" not in data:
        return ParsedDocument(
            parser_used="builtin-pdf",
            parser_version=PARSER_VERSION,
            page_count=0,
            pages=[],
            full_text="",
            is_corrupted=True,
            parse_warnings=["Corrupted PDF structure (no objects and missing %%EOF trailer)."],
            duration_ms=round((time.perf_counter() - start) * 1000, 2),
        )

    # Gather page objects (ordered as written)
    page_objs = [
        m.group(2)
        for m in objects
        if re.search(rb"/Type\s*/Page\b(?!s)", m.group(2))
    ]
    page_count = len(page_objs) or (1 if _STREAM_RE.search(data) else 0)
    if page_count > MAX_PDF_PAGES:
        return ParsedDocument(
            parser_used="builtin-pdf",
            parser_version=PARSER_VERSION,
            page_count=page_count,
            pages=[],
            full_text="",
            parse_warnings=[f"PDF exceeds maximum supported page count ({MAX_PDF_PAGES})."],
            duration_ms=round((time.perf_counter() - start) * 1000, 2),
        )

    # Map object number -> object body for /Contents references
    obj_map: dict[int, bytes] = {int(m.group(1)): m.group(2) for m in objects}

    pages: list[ParsedPage] = []
    if page_objs:
        for idx, body in enumerate(page_objs, start=1):
            rot_m = re.search(rb"/Rotate\s+(\d+)", body)
            rot = int(rot_m.group(1)) if rot_m else 0
            has_img = b"/Subtype /Image" in data or b"/Subtype/Image" in data or b"/XObject" in body
            content_ids: list[int] = []
            m_single = re.search(rb"/Contents\s+(\d+)\s+\d+\s+R", body)
            m_array = re.search(rb"/Contents\s*\[(.*?)\]", body, re.DOTALL)
            if m_single:
                content_ids.append(int(m_single.group(1)))
            elif m_array:
                content_ids.extend(int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", m_array.group(1)))

            page_texts: list[str] = []
            for cid in content_ids:
                cbody = obj_map.get(cid, b"")
                sm = _STREAM_RE.search(cbody)
                if sm:
                    header = cbody[: sm.start()]
                    decoded = _decompress_stream(sm.group(1), header)
                    if decoded is None:
                        warnings.append(f"Skipped unreadable or oversized stream on page {idx}.")
                        continue
                    t = _extract_stream_text(decoded)
                    if t:
                        page_texts.append(t)

            txt = "\n".join(page_texts).strip()
            pages.append(
                ParsedPage(
                    page_number=idx,
                    text=txt,
                    tables=_detect_tables_from_text(idx, txt),
                    has_images=has_img,
                    rotation_degrees=rot,
                    is_scanned=len(txt) < 20 and has_img,
                )
            )
    else:
        # Fallback: scan all streams directly
        texts: list[str] = []
        for m in objects:
            body = m.group(2)
            sm = _STREAM_RE.search(body)
            if sm and b"/Subtype /Image" not in body and b"/Subtype/Image" not in body:
                decoded = _decompress_stream(sm.group(1), body[: sm.start()])
                if decoded:
                    t = _extract_stream_text(decoded)
                    if t:
                        texts.append(t)
        txt = "\n".join(texts).strip()
        has_img = b"/Subtype /Image" in data or b"/Subtype/Image" in data
        pages.append(
            ParsedPage(
                page_number=1,
                text=txt,
                tables=_detect_tables_from_text(1, txt),
                has_images=has_img,
                is_scanned=len(txt) < 20 and has_img,
            )
        )

    full_text = "\n\n".join(p.text for p in pages if p.text).strip()
    is_scanned = page_count > 0 and len(full_text) < 20 and (
        any(p.has_images for p in pages) or b"/Subtype/Image" in data or b"/Subtype /Image" in data
    )
    ocr_status: OCRStatus = "not_required"
    if is_scanned:
        ocr_status, _, msg = _run_optional_ocr(data, ocr_backend=ocr_backend)
        if msg:
            warnings.append(msg)
    elif len(full_text) == 0 and page_count > 0:
        warnings.append("No extractable text found in PDF content streams.")

    if any(p.rotation_degrees % 360 != 0 for p in pages):
        warnings.append("One or more pages contain rotation metadata (/Rotate != 0).")

    return ParsedDocument(
        parser_used="builtin-pdf-synthetic-fallback",
        parser_version=PARSER_VERSION,
        page_count=page_count,
        pages=pages,
        full_text=full_text,
        is_corrupted=False,
        is_scanned=is_scanned,
        has_active_content=bool(active_flags),
        active_content_flags=active_flags,
        ocr_status=ocr_status,
        parse_warnings=warnings,
        duration_ms=round((time.perf_counter() - start) * 1000, 2),
    )


def parse_csv_bytes(data: bytes) -> ParsedDocument:
    start = time.perf_counter()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")

    reader = csv.reader(io.StringIO(text))
    rows = [r for r in reader if any(cell.strip() for cell in r)]
    if not rows:
        return ParsedDocument(
            parser_used="builtin-csv",
            parser_version=PARSER_VERSION,
            page_count=1,
            pages=[ParsedPage(page_number=1, text="")],
            full_text="",
            is_corrupted=True,
            parse_warnings=["CSV contains no non-empty rows."],
            duration_ms=round((time.perf_counter() - start) * 1000, 2),
        )

    headers = [h.strip() for h in rows[0]]
    body = [[c.strip() for c in r] for r in rows[1:]]
    raw_lines = [" | ".join(headers), *(" | ".join(r) for r in body)]
    full_text = "\n".join(raw_lines)
    table = ParsedTable(page_number=1, headers=headers, rows=body, raw_text=full_text)
    return ParsedDocument(
        parser_used="builtin-csv",
        parser_version=PARSER_VERSION,
        page_count=1,
        pages=[ParsedPage(page_number=1, text=full_text, tables=[table])],
        full_text=full_text,
        duration_ms=round((time.perf_counter() - start) * 1000, 2),
    )


def parse_text_bytes(data: bytes, *, extension: str) -> ParsedDocument:
    start = time.perf_counter()
    try:
        raw = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw = data.decode("cp1252", errors="replace")

    if extension == ".json":
        try:
            obj: Any = json.loads(raw)
            raw = json.dumps(obj, indent=2, ensure_ascii=False)
        except ValueError as exc:
            return ParsedDocument(
                parser_used="builtin-json",
                parser_version=PARSER_VERSION,
                page_count=0,
                pages=[],
                full_text="",
                is_corrupted=True,
                parse_warnings=[f"Invalid JSON: {exc}"],
                duration_ms=round((time.perf_counter() - start) * 1000, 2),
            )

    # Split form-feed `\f` into logical pages
    raw_pages = [p.strip() for p in raw.split("\f")] if "\f" in raw else [raw.strip()]
    pages = [
        ParsedPage(page_number=i, text=pt, tables=_detect_tables_from_text(i, pt))
        for i, pt in enumerate(raw_pages, start=1)
    ]
    full_text = "\n\n".join(p.text for p in pages if p.text)
    return ParsedDocument(
        parser_used=f"builtin-{extension.lstrip('.') or 'txt'}",
        parser_version=PARSER_VERSION,
        page_count=len(pages),
        pages=pages,
        full_text=full_text,
        duration_ms=round((time.perf_counter() - start) * 1000, 2),
    )


def parse_document_bytes(data: bytes, *, extension: str, ocr_backend: str = "none") -> ParsedDocument:
    ext = extension.lower()
    if ext == ".pdf":
        return parse_pdf_bytes(data, ocr_backend=ocr_backend)
    if ext == ".csv":
        return parse_csv_bytes(data)
    return parse_text_bytes(data, extension=ext)
