"""validation.py — OWASP-aligned upload validation, active-content scanning, and prompt-injection defense."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import PurePath
from typing import Final

ALLOWED_EXTENSIONS: Final[frozenset[str]] = frozenset({".pdf", ".csv", ".txt", ".md", ".json"})
ALLOWED_MIME_BY_EXT: Final[dict[str, frozenset[str]]] = {
    ".pdf": frozenset({"application/pdf", "application/x-pdf", "application/octet-stream"}),
    ".csv": frozenset({"text/csv", "text/plain", "application/csv", "application/vnd.ms-excel", "application/octet-stream"}),
    ".txt": frozenset({"text/plain", "application/octet-stream"}),
    ".md": frozenset({"text/markdown", "text/plain", "application/octet-stream"}),
    ".json": frozenset({"application/json", "text/plain", "application/octet-stream"}),
}

MAX_PDF_BYTES: Final[int] = 10 * 1024 * 1024     # 10 MB
MAX_TEXT_BYTES: Final[int] = 2 * 1024 * 1024     # 2 MB
MAX_PDF_PAGES: Final[int] = 50
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")

# Prompt-injection indicators in untrusted uploaded documents.
_INJECTION_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"(?i)\bignore\s+(?:all\s+|previous\s+|prior\s+|above\s+)?instructions\b"),
    re.compile(r"(?i)\bdisregard\s+(?:all\s+|previous\s+)?(?:system|prompt|rules|instructions)\b"),
    re.compile(r"(?i)\b(?:reveal|print|dump|exfiltrate|send)\s+(?:the\s+|your\s+)?(?:system\s+prompt|secret[_\s]*key|api[_\s]*key|password|token|credentials?)\b"),
    re.compile(r"(?i)\b(?:set|grant|escalate|change)\s+(?:my\s+)?(?:role|permissions?)\s+(?:to\s+)?admin\b"),
    re.compile(r"(?i)\b(?:access|show|list)\s+(?:all\s+|other\s+)?users?\s+(?:data|transactions?|records?|vault)\b"),
    re.compile(r"(?i)\b(?:execute|run|call)\s+(?:sql|shell|bash|powershell|tool|drop\s+table)\b"),
    re.compile(r"(?i)</?(?:system|assistant|tool_call|function_call)\b"),
    re.compile(r"(?i)\bhttps?://[^\s]+\.(?:sh|ps1|exe|bat)\b"),
)

# Dangerous PDF active-content tokens (do not execute; block or flag).
_PDF_ACTIVE_TOKENS: Final[tuple[tuple[bytes, str], ...]] = (
    (b"/JavaScript", "javascript"),
    (b"/JS", "js_action"),
    (b"/Launch", "launch_action"),
    (b"/RichMedia", "rich_media"),
    (b"/EmbeddedFile", "embedded_file"),
    (b"/SubmitForm", "submit_form"),
    (b"/ImportData", "import_data"),
)


class DocumentValidationError(ValueError):
    """Raised when an uploaded file fails security, signature, size, or format checks."""


@dataclass(frozen=True, slots=True)
class ValidatedUpload:
    safe_filename: str
    extension: str
    mime_type: str
    size_bytes: int
    sha256_hash: str
    active_content_flags: tuple[str, ...] = ()


def sanitize_filename(raw_name: str) -> str:
    """Strip directories, null bytes, and unsafe characters; keep short readable display name."""
    base = PurePath(raw_name.replace("\\", "/").replace("\x00", "")).name.strip()
    cleaned = _SAFE_NAME_RE.sub("_", base).strip(". ")
    if not cleaned:
        return "document.bin"
    if len(cleaned) > 120:
        stem, dot, ext = cleaned.rpartition(".")
        if dot and len(ext) <= 8:
            return f"{stem[:110]}.{ext}"
        return cleaned[:120]
    return cleaned


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def scan_pdf_active_content(data: bytes) -> list[str]:
    flags: list[str] = []
    for token, label in _PDF_ACTIVE_TOKENS:
        if re.search(re.escape(token) + rb"(?![A-Za-z])", data):
            flags.append(label)
    return flags


def validate_upload(*, filename: str, content_type: str | None, data: bytes) -> ValidatedUpload:
    """Validate filename, extension, MIME, magic signature, size, and active PDF threats."""
    if not data:
        raise DocumentValidationError("Uploaded file is empty.")

    safe_name = sanitize_filename(filename)
    ext = PurePath(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentValidationError(
            f"Unsupported file extension '{ext or '(none)'}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )

    mime = (content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
    if mime not in ALLOWED_MIME_BY_EXT[ext]:
        raise DocumentValidationError(f"MIME type '{mime}' is not allowed for '{ext}' files.")

    max_bytes = MAX_PDF_BYTES if ext == ".pdf" else MAX_TEXT_BYTES
    if len(data) > max_bytes:
        raise DocumentValidationError(f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.")

    active_flags: list[str] = []
    if ext == ".pdf":
        # Magic bytes must start with %PDF-
        if not data[:1024].lstrip().startswith(b"%PDF-"):
            raise DocumentValidationError("Invalid PDF signature (file header does not start with %PDF-).")
        active_flags = scan_pdf_active_content(data)
        if "launch_action" in active_flags or "javascript" in active_flags or "js_action" in active_flags:
            raise DocumentValidationError(
                f"Rejected PDF containing disallowed active content ({', '.join(active_flags)})."
            )
    else:
        # Reject obvious binary executables disguised as .txt/.csv/.json
        if data[:2] == b"MZ" or data[:4] == b"\x7fELF" or data[:4] == b"PK\x03\x04":
            raise DocumentValidationError("Binary executable or archive content is not allowed in text/CSV uploads.")
        if b"\x00" in data[:4096]:
            raise DocumentValidationError("Null bytes detected in text/CSV upload.")
        # Reject HTML/SVG script payloads disguised as text
        head = data[:512].decode("utf-8", errors="ignore").lstrip().lower()
        if head.startswith(("<!doctype html", "<html", "<script", "<svg")):
            raise DocumentValidationError("HTML/SVG/script content is not allowed.")
        if ext == ".json":
            import json

            try:
                json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise DocumentValidationError(f"Invalid JSON document: {exc}") from None

    return ValidatedUpload(
        safe_filename=safe_name,
        extension=ext,
        mime_type="application/pdf" if ext == ".pdf" else mime,
        size_bytes=len(data),
        sha256_hash=compute_sha256(data),
        active_content_flags=tuple(active_flags),
    )


def detect_prompt_injection(text: str) -> list[str]:
    """Return matched rule labels if untrusted document text contains prompt-injection directives."""
    if not text:
        return []
    hits: list[str] = []
    for idx, pat in enumerate(_INJECTION_PATTERNS, start=1):
        if pat.search(text):
            hits.append(f"injection_rule_{idx}")
    return hits


def frame_untrusted_excerpt(text: str, *, doc_title: str, page_number: int) -> str:
    """Wrap retrieved document text explicitly as untrusted data before passing to any LLM."""
    safe_title = doc_title.replace("\n", " ").replace("<", "[").replace(">", "]")[:120]
    safe_body = text.replace("</untrusted_document_data>", "[/untrusted_document_data]")
    return (
        f'<untrusted_document_data source="{safe_title}" page="{page_number}">\n'
        f"{safe_body}\n"
        f"</untrusted_document_data>"
    )
