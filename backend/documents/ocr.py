"""ocr.py — Optional, isolated OCR adapter interface for scanned/rotated financial documents.

Zero fabrication rule: if the configured OCR engine or system binary is not installed,
every adapter returns `ocr_status="blocked_no_ocr_engine"` with an explicit actionable message.
Never emits placeholder or simulated OCR text.
"""
from __future__ import annotations

import importlib.util
import io
import shutil
from dataclasses import dataclass
from typing import Protocol

from backend.documents.schemas import OCRStatus


@dataclass(frozen=True, slots=True)
class OcrResult:
    status: OCRStatus
    engine: str
    text: str | None = None
    rotation_applied: int = 0
    error: str | None = None


class OcrAdapter(Protocol):
    name: str

    def is_available(self) -> bool:
        ...

    def extract_text(self, pdf_bytes: bytes) -> OcrResult:
        ...


class DisabledOcrAdapter:
    name = "none"

    def is_available(self) -> bool:
        return False

    def extract_text(self, pdf_bytes: bytes) -> OcrResult:
        return OcrResult(
            status="blocked_no_ocr_engine",
            engine=self.name,
            error="No OCR engine configured (DOCUMENT_OCR_BACKEND=none). Install pytesseract + tesseract-ocr or paddleocr in an isolated worker.",
        )


class TesseractOcrAdapter:
    """CPU-friendly OCR via pytesseract + pdf2image + system tesseract binary (handles OSD rotation)."""

    name = "tesseract"

    def is_available(self) -> bool:
        return (
            importlib.util.find_spec("pytesseract") is not None
            and importlib.util.find_spec("pdf2image") is not None
            and shutil.which("tesseract") is not None
        )

    def extract_text(self, pdf_bytes: bytes) -> OcrResult:
        if not self.is_available():
            return OcrResult(
                status="blocked_no_ocr_engine",
                engine=self.name,
                error="Tesseract OCR unavailable: requires pytesseract, pdf2image, and system 'tesseract' binary.",
            )
        try:
            import pytesseract
            from pdf2image import convert_from_bytes

            images = convert_from_bytes(pdf_bytes, dpi=200, fmt="png")
            texts: list[str] = []
            last_rot = 0
            for img in images:
                # Detect orientation via Tesseract OSD when available
                try:
                    osd = pytesseract.image_to_osd(img)
                    for ln in osd.splitlines():
                        if ln.startswith("Rotate:"):
                            rot = int(ln.split(":", 1)[1].strip())
                            if rot in (90, 180, 270):
                                img = img.rotate(-rot, expand=True)
                                last_rot = rot
                except Exception:
                    pass
                texts.append(pytesseract.image_to_string(img, lang="eng"))
            full = "\n\f\n".join(t.strip() for t in texts).strip()
            return OcrResult(status="completed", engine=self.name, text=full, rotation_applied=last_rot)
        except Exception as exc:
            return OcrResult(status="failed", engine=self.name, error=f"Tesseract OCR failed: {exc}")


class PaddleOcrAdapter:
    """Isolated CPU mobile OCR via PaddleOCR (Apache-2.0, ~1-3 GB RAM)."""

    name = "paddleocr"

    def is_available(self) -> bool:
        return importlib.util.find_spec("paddleocr") is not None

    def extract_text(self, pdf_bytes: bytes) -> OcrResult:
        if not self.is_available():
            return OcrResult(
                status="blocked_no_ocr_engine",
                engine=self.name,
                error="PaddleOCR unavailable: install 'paddlepaddle paddleocr' in an isolated worker.",
            )
        try:
            from paddleocr import PaddleOCR

            ocr = PaddleOCR(use_angle_cls=True, lang="en", use_gpu=False, show_log=False)
            if importlib.util.find_spec("pdf2image") is not None:
                from pdf2image import convert_from_bytes
                import numpy as np

                images = convert_from_bytes(pdf_bytes, dpi=200)
                pages_txt: list[str] = []
                for img in images:
                    res = ocr.ocr(np.array(img), cls=True)
                    lines = [line[1][0] for block in (res or []) for line in (block or [])]
                    pages_txt.append("\n".join(lines))
                return OcrResult(status="completed", engine=self.name, text="\n\f\n".join(pages_txt).strip())
            return OcrResult(
                status="blocked_no_ocr_engine",
                engine=self.name,
                error="PaddleOCR installed but 'pdf2image' / poppler is missing for PDF rasterization.",
            )
        except Exception as exc:
            return OcrResult(status="failed", engine=self.name, error=f"PaddleOCR failed: {exc}")


class DoclingOcrAdapter:
    """Heavyweight layout/table/OCR adapter via Docling (MIT, ~8-16 GB RAM)."""

    name = "docling"

    def is_available(self) -> bool:
        return importlib.util.find_spec("docling") is not None

    def extract_text(self, pdf_bytes: bytes) -> OcrResult:
        if not self.is_available():
            return OcrResult(
                status="blocked_no_ocr_engine",
                engine=self.name,
                error="Docling unavailable: install 'docling' in a dedicated worker container.",
            )
        try:
            import tempfile
            from docling.document_converter import DocumentConverter

            with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
                tmp.write(pdf_bytes)
                tmp.flush()
                conv = DocumentConverter().convert(tmp.name)
                md = conv.document.export_to_markdown()
            return OcrResult(status="completed", engine=self.name, text=md.strip())
        except Exception as exc:
            return OcrResult(status="failed", engine=self.name, error=f"Docling conversion failed: {exc}")


def get_ocr_adapter(backend: str = "none") -> OcrAdapter:
    key = (backend or "none").strip().lower()
    if key == "tesseract":
        return TesseractOcrAdapter()
    if key == "paddleocr":
        return PaddleOcrAdapter()
    if key == "docling":
        return DoclingOcrAdapter()
    return DisabledOcrAdapter()
