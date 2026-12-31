"""classifier.py — Deterministic Tier 1 & Tier 2 financial document classifier."""
from __future__ import annotations

import re
from typing import Final

from backend.documents.schemas import ClassificationResult, DocType, ParsedDocument

_RULES: Final[tuple[tuple[DocType, tuple[tuple[str, float], ...]], ...]] = (
    ("form16", (
        (r"\bform\s*(?:no\.?\s*)?16\b", 0.55),
        (r"\bcertificate\s+under\s+section\s+203\b", 0.45),
        (r"\bpart\s*[ab]\b", 0.15),
        (r"\bsection\s+17\(1\)\b", 0.25),
        (r"\bdeductor\b", 0.15),
    )),
    ("form26as", (
        (r"\bform\s*26\s*as\b", 0.65),
        (r"\btax\s+credit\s+statement\b", 0.45),
        (r"\bpart\s*i\s*[-–]?\s*details\s+of\s+tax\s+deducted\b", 0.35),
        (r"\btraces\b", 0.20),
    )),
    ("ais_tis", (
        (r"\bannual\s+information\s+statement\b", 0.65),
        (r"\btaxpayer\s+information\s+summary\b", 0.60),
        (r"\b(?:ais|tis)\s*(?:summary|statement|fy|for\s+fy|[-–])\b", 0.40),
        (r"\btds/tcs\s+information\b", 0.30),
        (r"\bsft[- ]?\d+", 0.25),
    )),
    ("salary_slip", (
        (r"\b(?:salary\s+slip|pay\s*slip|payroll\s+statement)\b", 0.65),
        (r"\bbasic\s+(?:salary|pay)\b", 0.25),
        (r"\bnet\s+(?:pay|salary|take[- ]home)\b", 0.25),
        (r"\bgross\s+earnings\b", 0.25),
    )),
    ("bank_statement", (
        (r"\b(?:bank\s+statement|account\s+statement|statement\s+of\s+account)\b", 0.60),
        (r"\bopening\s+balance\b", 0.25),
        (r"\bclosing\s+balance\b", 0.25),
        (r"\b(?:debit|withdrawal)\b.*\b(?:credit|deposit)\b", 0.25),
        (r"\bifsc\b", 0.15),
    )),
    ("rent_receipt", (
        (r"\brent\s+receipt\b", 0.70),
        (r"\blandlord\b", 0.25),
        (r"\bmonthly\s+rent\b", 0.20),
        (r"\bhouse\s+rent\b", 0.20),
    )),
    ("health_insurance_receipt", (
        (r"\b(?:health\s+insurance|mediclaim)\b", 0.55),
        (r"\b80d\b", 0.35),
        (r"\bpolicy\s+(?:no|number|premium)\b", 0.25),
        (r"\bpreventive\s+health\s+check", 0.25),
    )),
    ("investment_proof", (
        (r"\b(?:elss|ppf|epf|nps|tier[- ]?1|80ccd|80c)\b", 0.45),
        (r"\b(?:investment\s+(?:proof|receipt|certificate)|contribution\s+statement|mutual\s+fund\s+statement)\b", 0.45),
        (r"\bfolio\s*(?:no|number)\b", 0.20),
        (r"\blife\s+insurance\s+premium\b", 0.30),
    )),
    ("invoice", (
        (r"\b(?:tax\s+invoice|gst\s+invoice|invoice\s+(?:no|number))\b", 0.65),
        (r"\bgstin\b", 0.25),
        (r"\b(?:cgst|sgst|igst)\b", 0.25),
        (r"\bamount\s+payable\b", 0.15),
    )),
)

_NON_FINANCIAL_MARKERS = re.compile(
    r"\b(?:recipe|ingredients|novel|chapter\s+\d+|weather\s+forecast|song\s+lyrics|travel\s+blog|cat\s+photo)\b",
    re.IGNORECASE,
)


def classify_document(filename: str, parsed: ParsedDocument, *, extension: str) -> ClassificationResult:
    """Classify parsed document into Tier 1/2 supported type, uncertain, or unsupported."""
    if parsed.is_corrupted or parsed.is_encrypted:
        return ClassificationResult(
            doc_type="unsupported",
            confidence=0.0,
            needs_confirmation=True,
            reasons=parsed.parse_warnings or ["Document could not be read."],
        )

    if parsed.is_scanned and len(parsed.full_text.strip()) < 20:
        return ClassificationResult(
            doc_type="uncertain",
            confidence=0.0,
            needs_confirmation=True,
            reasons=["Scanned document requires OCR before reliable classification."],
        )

    haystack = f"{filename}\n{parsed.full_text[:6000]}".lower()

    # Check CSV statement table headers explicitly
    if extension == ".csv" and parsed.pages and parsed.pages[0].tables:
        hdrs = " ".join(parsed.pages[0].tables[0].headers).lower()
        if ("date" in hdrs) and any(k in hdrs for k in ("debit", "credit", "amount", "withdrawal", "deposit")):
            return ClassificationResult(
                doc_type="csv_statement",
                confidence=0.92,
                needs_confirmation=False,
                reasons=["Matched CSV transaction statement headers."],
            )

    best_type: DocType = "uncertain"
    best_score = 0.0
    best_reasons: list[str] = []

    for doc_type, patterns in _RULES:
        score = 0.0
        reasons: list[str] = []
        for pat, weight in patterns:
            if re.search(pat, haystack, re.IGNORECASE):
                score += weight
                reasons.append(f"Matched pattern '{pat}'")
        if score > best_score:
            best_score = score
            best_type = doc_type
            best_reasons = reasons

    # CSV fallback if tabular finance clues weren't Form/AIS/etc.
    if extension == ".csv" and best_score < 0.55:
        if any(k in haystack for k in ("transaction", "debit", "credit", "amount", "balance")):
            return ClassificationResult(
                doc_type="csv_statement",
                confidence=0.70,
                needs_confirmation=False,
                reasons=["CSV contains transaction/balance columns."],
            )

    conf = min(0.99, round(best_score, 3))
    if best_score < 0.30:
        if _NON_FINANCIAL_MARKERS.search(haystack) or not re.search(r"(?:₹|rs\.?|inr|\btax\b|\bsalary\b|\btds\b|\bbank\b|\brent\b|\binvoice\b|\bdebit\b|\bcredit\b)", haystack, re.IGNORECASE):
            return ClassificationResult(
                doc_type="unsupported",
                confidence=round(max(0.0, conf), 3),
                needs_confirmation=True,
                reasons=["No supported financial document indicators found."],
            )
        return ClassificationResult(
            doc_type="uncertain",
            confidence=conf,
            needs_confirmation=True,
            reasons=["Ambiguous financial content; user confirmation required."],
        )

    return ClassificationResult(
        doc_type=best_type,
        confidence=conf,
        needs_confirmation=conf < 0.55,
        reasons=best_reasons[:4],
    )
