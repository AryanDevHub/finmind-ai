"""extractor.py — Structured Indian financial field extraction with verbatim evidence spans.

Every extracted fact retains:
  - exact source page number
  - verbatim quote / table-cell evidence
  - normalized Decimal & integer paise (INR)
  - extraction_method & parser_version
  - validation_status (`extracted`, `conflicting`, etc. — NEVER auto-`confirmed`!)
"""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Final

from backend.documents import PARSER_VERSION
from backend.documents.schemas import DocType, EvidenceSpan, ExtractedFactDraft, ParsedDocument
from backend.money import to_paise

_AMOUNT_RE = r"(?:\(\s*)?(?:₹|rs\.?|inr)?\s*[-+]?\d[\d,]*(?:\.\d{1,2})?(?:\s*\))?(?:\s*(?:dr|cr))?"

_FY_RE = re.compile(r"\b(?:FY|Financial\s+Year)\s*[:\-]?\s*(20\d{2})\s*[-–/]\s*(\d{2,4})\b", re.IGNORECASE)
_AY_RE = re.compile(r"\b(?:AY|Assessment\s+Year)\s*[:\-]?\s*(20\d{2})\s*[-–/]\s*(\d{2,4})\b", re.IGNORECASE)


def parse_indian_amount(raw: str) -> Decimal | None:
    """Parse INR amounts including lakh/crore commas, ₹/Rs./INR, parentheses negatives, and Dr/Cr."""
    if not raw:
        return None
    s = raw.strip()
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1].strip()
    if re.search(r"\bdr\b", s, re.IGNORECASE):
        neg = True
    s = re.sub(r"(?i)(?:₹|rs\.?|inr|\bdr\b|\bcr\b|\s+)", "", s)
    s = s.replace(",", "")
    if not s or not re.fullmatch(r"[-+]?\d+(?:\.\d{1,2})?", s):
        return None
    try:
        val = Decimal(s)
    except InvalidOperation:
        return None
    if not val.is_finite():
        return None
    if neg and val > 0:
        val = -val
    return val


def parse_indian_date(raw: str) -> date | None:
    s = raw.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%d-%m-%y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def extract_financial_year(text: str) -> tuple[str | None, bool]:
    """Extract canonical 'FY YYYY-YY' (also converts AY YYYY-YY). Returns (fy, has_conflict)."""
    fys: set[str] = set()
    for m in _FY_RE.finditer(text):
        sy = int(m.group(1))
        ey = m.group(2)[-2:]
        if (sy + 1) % 100 == int(ey):
            fys.add(f"FY {sy}-{ey}")
    if not fys:
        for m in _AY_RE.finditer(text):
            ay_start = int(m.group(1))
            fy_start = ay_start - 1
            fys.add(f"FY {fy_start}-{str(ay_start)[-2:]}")
    if len(fys) == 1:
        return next(iter(fys)), False
    if len(fys) > 1:
        return sorted(fys)[0], True
    return None, False


def _find_amount_fact(
    parsed: ParsedDocument,
    *,
    doc_type: DocType,
    field_key: str,
    patterns: tuple[str, ...],
    fy: str | None,
    allow_negative: bool = False,
) -> ExtractedFactDraft | None:
    for page in parsed.pages:
        for line in page.text.splitlines():
            clean_line = line.strip()
            if not clean_line:
                continue
            for pat in patterns:
                m = re.search(pat, clean_line, re.IGNORECASE)
                if not m:
                    continue
                raw_val = m.group(1).strip()
                amt = parse_indian_amount(raw_val)
                if amt is None:
                    continue
                if not allow_negative and amt < 0:
                    continue
                return ExtractedFactDraft(
                    field_key=field_key,
                    doc_type=doc_type,
                    financial_year=fy,
                    raw_value=raw_val,
                    normalized_amount=amt,
                    normalized_amount_paise=to_paise(amt),
                    currency="INR",
                    extraction_method="regex_line_evidence",
                    parser_version=PARSER_VERSION,
                    validation_status="extracted",
                    confidence=0.82,
                    evidence=EvidenceSpan(page_number=page.page_number, quote=clean_line[:450]),
                )
    return None


def _find_text_fact(
    parsed: ParsedDocument,
    *,
    doc_type: DocType,
    field_key: str,
    patterns: tuple[str, ...],
    fy: str | None,
) -> ExtractedFactDraft | None:
    for page in parsed.pages:
        for line in page.text.splitlines():
            clean_line = line.strip()
            for pat in patterns:
                m = re.search(pat, clean_line, re.IGNORECASE)
                if not m:
                    continue
                val = m.group(1).strip(" |:-,")
                if not val:
                    continue
                return ExtractedFactDraft(
                    field_key=field_key,
                    doc_type=doc_type,
                    financial_year=fy,
                    raw_value=val,
                    normalized_text=val[:160],
                    currency=None,
                    extraction_method="regex_line_evidence",
                    parser_version=PARSER_VERSION,
                    validation_status="extracted",
                    confidence=0.78,
                    evidence=EvidenceSpan(page_number=page.page_number, quote=clean_line[:450]),
                )
    return None


def _extract_statement_table_facts(
    parsed: ParsedDocument,
    *,
    doc_type: DocType,
    fy: str | None,
) -> list[ExtractedFactDraft]:
    """Extract deterministic totals + duplicate reference checks from statement tables."""
    facts: list[ExtractedFactDraft] = []
    total_debit = Decimal("0")
    total_credit = Decimal("0")
    txn_count = 0
    seen_refs: dict[str, int] = {}
    dup_refs: list[str] = []
    evidence_line = ""
    evidence_page = 1

    for page in parsed.pages:
        for table in page.tables:
            hdrs = [h.lower() for h in table.headers]
            debit_idx = next((i for i, h in enumerate(hdrs) if re.search(r"\b(?:debit|withdrawal|dr)\b", h)), None)
            credit_idx = next((i for i, h in enumerate(hdrs) if re.search(r"\b(?:credit|deposit|cr)\b", h)), None)
            ref_idx = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("ref", "utr", "txn id", "reference"))), None)
            amt_idx = next((i for i, h in enumerate(hdrs) if h == "amount"), None)
            if debit_idx is None and credit_idx is None and amt_idx is None:
                continue
            evidence_page = page.page_number
            evidence_line = " | ".join(table.headers)[:400]
            for r_i, row in enumerate(table.rows, start=1):
                txn_count += 1
                if debit_idx is not None and debit_idx < len(row):
                    d = parse_indian_amount(row[debit_idx])
                    if d is not None:
                        total_debit += abs(d)
                if credit_idx is not None and credit_idx < len(row):
                    c = parse_indian_amount(row[credit_idx])
                    if c is not None:
                        total_credit += abs(c)
                if debit_idx is None and credit_idx is None and amt_idx is not None and amt_idx < len(row):
                    a = parse_indian_amount(row[amt_idx])
                    if a is not None:
                        if a < 0:
                            total_debit += abs(a)
                        else:
                            total_credit += a
                if ref_idx is not None and ref_idx < len(row):
                    ref = row[ref_idx].strip()
                    if ref:
                        seen_refs[ref] = seen_refs.get(ref, 0) + 1
                        if seen_refs[ref] == 2:
                            dup_refs.append(ref)

    if txn_count > 0:
        facts.append(
            ExtractedFactDraft(
                field_key="statement_txn_count",
                doc_type=doc_type,
                financial_year=fy,
                raw_value=str(txn_count),
                normalized_amount=Decimal(txn_count),
                currency=None,
                extraction_method="table_aggregation",
                parser_version=PARSER_VERSION,
                confidence=0.9,
                evidence=EvidenceSpan(page_number=evidence_page, quote=evidence_line),
            )
        )
        facts.append(
            ExtractedFactDraft(
                field_key="total_debits",
                doc_type=doc_type,
                financial_year=fy,
                raw_value=str(total_debit),
                normalized_amount=total_debit,
                normalized_amount_paise=to_paise(total_debit),
                currency="INR",
                extraction_method="table_aggregation",
                parser_version=PARSER_VERSION,
                confidence=0.9,
                evidence=EvidenceSpan(page_number=evidence_page, quote=evidence_line),
            )
        )
        facts.append(
            ExtractedFactDraft(
                field_key="total_credits",
                doc_type=doc_type,
                financial_year=fy,
                raw_value=str(total_credit),
                normalized_amount=total_credit,
                normalized_amount_paise=to_paise(total_credit),
                currency="INR",
                extraction_method="table_aggregation",
                parser_version=PARSER_VERSION,
                confidence=0.9,
                evidence=EvidenceSpan(page_number=evidence_page, quote=evidence_line),
            )
        )
    if dup_refs:
        facts.append(
            ExtractedFactDraft(
                field_key="duplicate_txn_references",
                doc_type=doc_type,
                financial_year=fy,
                raw_value=", ".join(dup_refs[:10]),
                normalized_text=", ".join(dup_refs[:10]),
                currency=None,
                extraction_method="table_validation",
                parser_version=PARSER_VERSION,
                validation_status="conflicting",
                validation_note=f"Detected {len(dup_refs)} duplicate transaction reference(s).",
                confidence=0.95,
                evidence=EvidenceSpan(page_number=evidence_page, quote=f"Duplicate refs: {', '.join(dup_refs[:5])}"),
            )
        )
    return facts


_COMMON_EMPLOYER_PATS = (
    r"(?:employer|company|deductor)(?:\s*name)?\s*[:\-]\s*([^|\n]{3,80})",
)

_FIELD_SPECS: Final[dict[DocType, tuple[tuple[str, tuple[str, ...], bool], ...]]] = {
    "form16": (
        ("gross_salary", (rf"(?:gross\s+salary(?:\s+u/s\s+17\(\d+\))?|salary\s+u/s\s+17\(\d+\)|total\s+salary)\s*[:\-]?\s*({_AMOUNT_RE})",), False),
        ("standard_deduction", (rf"standard\s+deduction(?:\s+u/s\s+16\([a-z]+\))?\s*[:\-]?\s*({_AMOUNT_RE})",), False),
        ("deduction_80c", (rf"(?:section\s+)?80c\b[^0-9₹(\-\n]{{0,24}}[:\-]?\s*({_AMOUNT_RE})",), False),
        ("deduction_80d", (rf"(?:section\s+)?80d\b[^0-9₹(\-\n]{{0,24}}[:\-]?\s*({_AMOUNT_RE})",), False),
        ("nps_80ccd1b", (rf"(?:80ccd\s*\(?1b\)?|nps\s+tier[- ]?1)\s*[:\-]?\s*({_AMOUNT_RE})",), False),
        ("taxable_income", (rf"(?:total\s+taxable\s+income|net\s+taxable\s+income|taxable\s+income)\s*[:\-]?\s*({_AMOUNT_RE})",), False),
        ("tds_deducted", (rf"(?:total\s+tds(?:\s+deducted(?:\s*&\s*deposited)?)?|tds\s+deducted(?:\s*&\s*deposited)?|total\s+tax\s+deducted)\s*[:\-]?\s*({_AMOUNT_RE})",), False),
    ),
    "ais_tis": (
        ("tds_deducted", (rf"(?:salary\s+tds|total\s+tds|tds\s+reported|tds\s+credit)[^0-9₹(\-]{{0,28}}({_AMOUNT_RE})",), False),
        ("interest_income", (rf"(?:savings\s+(?:bank\s+)?interest|interest\s+income)[^0-9₹(\-]{{0,28}}({_AMOUNT_RE})",), False),
        ("dividend_income", (rf"(?:dividend\s+income|equity\s+dividend)[^0-9₹(\-]{{0,28}}({_AMOUNT_RE})",), False),
    ),
    "form26as": (
        ("tds_deducted", (rf"(?:total\s+tds|total\s+tax\s+deducted|tds\s+deposited|tds\s+credit)[^0-9₹(\-]{{0,28}}({_AMOUNT_RE})",), False),
        ("gross_salary", (rf"(?:amount\s+paid/credited|gross\s+salary)[^0-9₹(\-]{{0,28}}({_AMOUNT_RE})",), False),
    ),
    "salary_slip": (
        ("gross_salary", (rf"(?:gross\s+(?:salary|earnings|pay))[^0-9₹(\-]{{0,24}}({_AMOUNT_RE})",), False),
        ("basic_salary", (rf"(?:basic\s+(?:salary|pay))[^0-9₹(\-]{{0,24}}({_AMOUNT_RE})",), False),
        ("hra_received", (rf"(?:hra(?:\s+received)?|house\s+rent\s+allowance)[^0-9₹(\-]{{0,24}}({_AMOUNT_RE})",), False),
        ("tds_deducted", (rf"(?:tds|income\s+tax\s+deducted)[^0-9₹(\-]{{0,24}}({_AMOUNT_RE})",), False),
        ("net_salary", (rf"(?:net\s+(?:salary|pay|take[- ]home))[^0-9₹(\-]{{0,24}}({_AMOUNT_RE})",), False),
    ),
    "bank_statement": (
        ("opening_balance", (rf"opening\s+balance[^0-9₹(\-]{{0,20}}({_AMOUNT_RE})",), True),
        ("closing_balance", (rf"closing\s+balance[^0-9₹(\-]{{0,20}}({_AMOUNT_RE})",), True),
    ),
    "csv_statement": (
        ("opening_balance", (rf"opening\s+balance[^0-9₹(\-]{{0,20}}({_AMOUNT_RE})",), True),
        ("closing_balance", (rf"closing\s+balance[^0-9₹(\-]{{0,20}}({_AMOUNT_RE})",), True),
    ),
    "rent_receipt": (
        ("monthly_rent", (rf"monthly\s+rent[^0-9₹(\-]{{0,20}}({_AMOUNT_RE})",), False),
        ("annual_rent", (rf"(?:annual\s+rent|total\s+rent\s+paid)[^0-9₹(\-]{{0,20}}({_AMOUNT_RE})",), False),
    ),
    "health_insurance_receipt": (
        ("deduction_80d", (rf"(?:total\s+premium|premium\s+paid|80d(?:\s+premium)?|mediclaim)[^0-9₹(\-]{{0,28}}({_AMOUNT_RE})",), False),
    ),
    "investment_proof": (
        ("deduction_80c", (rf"(?:elss|ppf|epf|80c|total\s+investment|life\s+insurance\s+premium)[^0-9₹(\-]{{0,28}}({_AMOUNT_RE})",), False),
        ("nps_80ccd1b", (rf"(?:80ccd\s*\(?1b\)?|nps\s+(?:tier[- ]?1|contribution))[^0-9₹(\-]{{0,28}}({_AMOUNT_RE})",), False),
    ),
    "invoice": (
        ("invoice_total", (rf"(?:grand\s+total|total\s+amount|amount\s+payable|invoice\s+total)[^0-9₹(\-]{{0,24}}({_AMOUNT_RE})",), False),
        ("gst_amount", (rf"(?:total\s+gst|gst\s+amount|igst|cgst)[^0-9₹(\-]{{0,24}}({_AMOUNT_RE})",), False),
    ),
}


def extract_structured_facts(parsed: ParsedDocument, *, doc_type: DocType) -> tuple[str | None, list[ExtractedFactDraft], list[str]]:
    """Extract typed facts, FY, and validation warnings for a classified document."""
    warnings: list[str] = []
    if doc_type in ("unsupported", "uncertain") or parsed.is_corrupted or parsed.is_encrypted:
        return None, [], warnings

    fy, fy_conflict = extract_financial_year(parsed.full_text)
    if fy_conflict:
        warnings.append("Multiple conflicting financial years detected inside document.")

    facts: list[ExtractedFactDraft] = []
    if fy:
        fy_line = next(
            (ln.strip() for p in parsed.pages for ln in p.text.splitlines() if re.search(r"FY|AY|Year", ln, re.IGNORECASE)),
            fy,
        )
        facts.append(
            ExtractedFactDraft(
                field_key="financial_year",
                doc_type=doc_type,
                financial_year=fy,
                raw_value=fy,
                normalized_text=fy,
                currency=None,
                extraction_method="regex_line_evidence",
                parser_version=PARSER_VERSION,
                validation_status="conflicting" if fy_conflict else "extracted",
                validation_note="Conflicting FY mentions in document." if fy_conflict else None,
                confidence=0.9 if not fy_conflict else 0.4,
                evidence=EvidenceSpan(page_number=1, quote=fy_line[:450]),
            )
        )

    if doc_type in ("form16", "salary_slip", "form26as"):
        emp = _find_text_fact(parsed, doc_type=doc_type, field_key="employer_name", patterns=_COMMON_EMPLOYER_PATS, fy=fy)
        if emp:
            facts.append(emp)

    if doc_type == "rent_receipt":
        landlord = _find_text_fact(parsed, doc_type=doc_type, field_key="landlord_name", patterns=(r"landlord(?:\s*name)?\s*[:\-]\s*([^|\n]{3,80})",), fy=fy)
        if landlord:
            facts.append(landlord)

    for field_key, pats, allow_neg in _FIELD_SPECS.get(doc_type, ()):
        found = _find_amount_fact(parsed, doc_type=doc_type, field_key=field_key, patterns=pats, fy=fy, allow_negative=allow_neg)
        if found is not None:
            facts.append(found)

    if doc_type in ("bank_statement", "csv_statement"):
        facts.extend(_extract_statement_table_facts(parsed, doc_type=doc_type, fy=fy))

    # Cross-field validation: salary component double-count sanity
    by_key = {f.field_key: f for f in facts}
    if doc_type == "salary_slip" and "gross_salary" in by_key and "basic_salary" in by_key and "hra_received" in by_key:
        gross = by_key["gross_salary"].normalized_amount or Decimal("0")
        basic = by_key["basic_salary"].normalized_amount or Decimal("0")
        hra = by_key["hra_received"].normalized_amount or Decimal("0")
        if basic + hra > gross and gross > 0:
            warnings.append("Salary validation warning: basic + HRA exceeds extracted gross salary.")
            by_key["gross_salary"].validation_status = "conflicting"
            by_key["gross_salary"].validation_note = "Basic + HRA exceeds gross salary."

    # Cross-field validation: bank statement opening + credits - debits == closing
    if doc_type in ("bank_statement", "csv_statement"):
        keys_needed = ("opening_balance", "total_credits", "total_debits", "closing_balance")
        if all(k in by_key and by_key[k].normalized_amount is not None for k in keys_needed):
            expected = (
                (by_key["opening_balance"].normalized_amount or Decimal("0"))
                + (by_key["total_credits"].normalized_amount or Decimal("0"))
                - (by_key["total_debits"].normalized_amount or Decimal("0"))
            )
            actual = by_key["closing_balance"].normalized_amount or Decimal("0")
            diff = abs(expected - actual)
            if diff > Decimal("0.50"):
                warnings.append(f"Bank balance mismatch: expected closing {expected}, extracted closing {actual} (diff {diff}).")
                by_key["closing_balance"].validation_status = "conflicting"
                by_key["closing_balance"].validation_note = f"Expected {expected} from opening+credits-debits; diff {diff}."

    # Cross-field validation: rent receipt annual_rent vs 12 * monthly_rent
    if doc_type == "rent_receipt" and "monthly_rent" in by_key and "annual_rent" in by_key:
        m = by_key["monthly_rent"].normalized_amount or Decimal("0")
        a = by_key["annual_rent"].normalized_amount or Decimal("0")
        if m > 0 and a > m * 12:
            warnings.append("Annual rent exceeds 12 × monthly rent; verify receipt period.")

    return fy, facts, warnings
