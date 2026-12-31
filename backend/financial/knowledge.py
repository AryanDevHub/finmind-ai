"""knowledge.py — Authoritative, versioned public Indian tax knowledge base (strictly separate from private user docs).

Every entry records official issuing authority, URL, legislation, section, tax period, effective date,
SHA-256 content checksum, and verification status. Draft / unverified FY 2026-27 entries are explicitly
flagged `requires_review` and excluded by default when `include_unverified=False`.
"""
from __future__ import annotations

import hashlib
import re
from typing import Literal

from pydantic import BaseModel

VerificationStatus = Literal["verified_summary", "historical", "requires_review", "superseded"]

_TOKEN_RE = re.compile(r"[a-z0-9₹]+", re.IGNORECASE)


class KnowledgeEntry(BaseModel):
    doc_id: str
    title: str
    issuing_authority: str
    source_url: str
    legislation: str
    section_ref: str
    tax_period: str  # e.g. "FY 2025-26" or "ALL"
    effective_from: str
    effective_to: str | None = None
    parser_version: str = "curated-manifest-v1"
    verification_status: VerificationStatus
    superseded_by: str | None = None
    content: str
    keywords: tuple[str, ...] = ()

    @property
    def content_checksum(self) -> str:
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()


# Reviewed public knowledge manifest — grounded in official primary portals verified 2026-12-31.
# NOTE: No fabricated verbatim Gazette quotes; concise structured summaries link to official primary portals.
KNOWLEDGE_MANIFEST: tuple[KnowledgeEntry, ...] = (
    KnowledgeEntry(
        doc_id="kb-115bac-fy2526",
        title="New Tax Regime Slabs & Default Status — FY 2025-26",
        issuing_authority="Ministry of Finance / CBDT",
        source_url="https://www.incometax.gov.in/",
        legislation="Finance Act, 2025",
        section_ref="Sec 115BAC(1A)",
        tax_period="FY 2025-26",
        effective_from="2025-04-01",
        effective_to="2026-03-31",
        verification_status="verified_summary",
        content=(
            "Under Finance Act, 2025 (FY 2025-26 / AY 2026-27), New Regime Sec 115BAC slabs are: "
            "0-4L: 0%, 4-8L: 5%, 8-12L: 10%, 12-16L: 15%, 16-20L: 20%, 20-24L: 25%, above 24L: 30%. "
            "Applies uniformly regardless of age for resident individuals."
        ),
        keywords=("new regime", "slabs", "115bac", "fy 2025-26", "rate", "4 lakh", "24 lakh"),
    ),
    KnowledgeEntry(
        doc_id="kb-115bac-fy2425",
        title="New Tax Regime Slabs — FY 2024-25 (Historical)",
        issuing_authority="Ministry of Finance / CBDT",
        source_url="https://www.incometax.gov.in/",
        legislation="Finance (No. 2) Act, 2024",
        section_ref="Sec 115BAC(1A)",
        tax_period="FY 2024-25",
        effective_from="2024-04-01",
        effective_to="2025-03-31",
        verification_status="historical",
        superseded_by="kb-115bac-fy2526",
        content=(
            "For FY 2024-25 (AY 2025-26), New Regime Sec 115BAC slabs were: "
            "0-3L: 0%, 3-7L: 5%, 7-10L: 10%, 10-12L: 15%, 12-15L: 20%, above 15L: 30%."
        ),
        keywords=("new regime", "slabs", "115bac", "fy 2024-25", "3 lakh", "7 lakh", "15 lakh"),
    ),
    KnowledgeEntry(
        doc_id="kb-87a-fy2526",
        title="Section 87A Rebate & Marginal Relief — New Regime FY 2025-26",
        issuing_authority="Ministry of Finance / CBDT",
        source_url="https://incometaxindia.gov.in/",
        legislation="Finance Act, 2025",
        section_ref="Sec 87A",
        tax_period="FY 2025-26",
        effective_from="2025-04-01",
        effective_to="2026-03-31",
        verification_status="verified_summary",
        content=(
            "Resident individuals opting for New Regime in FY 2025-26 get Sec 87A rebate up to ₹60,000 when "
            "taxable income does not exceed ₹12,00,000 (effectively zero slab tax). Above ₹12,00,000, marginal "
            "relief caps tax before cess to the amount exceeding ₹12,00,000. Special-rate incomes are excluded."
        ),
        keywords=("rebate", "87a", "12 lakh", "60000", "marginal relief", "zero tax"),
    ),
    KnowledgeEntry(
        doc_id="kb-87a-fy2425",
        title="Section 87A Rebate — New Regime FY 2024-25",
        issuing_authority="Ministry of Finance / CBDT",
        source_url="https://incometaxindia.gov.in/",
        legislation="Finance (No. 2) Act, 2024",
        section_ref="Sec 87A",
        tax_period="FY 2024-25",
        effective_from="2024-04-01",
        effective_to="2025-03-31",
        verification_status="historical",
        superseded_by="kb-87a-fy2526",
        content=(
            "For FY 2024-25 New Regime, Sec 87A rebate was up to ₹25,000 for resident taxable income up to "
            "₹7,00,000, with marginal relief capping tax before cess to excess income above ₹7,00,000."
        ),
        keywords=("rebate", "87a", "7 lakh", "25000", "marginal relief", "fy 2024-25"),
    ),
    KnowledgeEntry(
        doc_id="kb-87a-old",
        title="Section 87A Rebate — Old Regime",
        issuing_authority="CBDT",
        source_url="https://incometaxindia.gov.in/",
        legislation="Income-tax Act, 1961",
        section_ref="Sec 87A",
        tax_period="ALL",
        effective_from="2020-04-01",
        verification_status="verified_summary",
        content=(
            "Under the Old Regime, resident individuals with total taxable income up to ₹5,00,000 qualify for "
            "a maximum Sec 87A rebate of ₹12,500. No marginal relief applies immediately above ₹5,00,000."
        ),
        keywords=("old regime", "87a", "5 lakh", "12500", "rebate"),
    ),
    KnowledgeEntry(
        doc_id="kb-std-deduction",
        title="Standard Deduction for Salaried Employees (Sec 16(ia))",
        issuing_authority="Ministry of Finance / CBDT",
        source_url="https://www.incometax.gov.in/",
        legislation="Finance (No. 2) Act, 2024 & Finance Act, 2025",
        section_ref="Sec 16(ia)",
        tax_period="FY 2025-26",
        effective_from="2024-04-01",
        verification_status="verified_summary",
        content=(
            "Salaried employees and pensioners receive a standard deduction of ₹75,000 under the New Regime "
            "(effective FY 2024-25 onwards) and ₹50,000 under the Old Regime, capped at gross salary."
        ),
        keywords=("standard deduction", "16(ia)", "75000", "50000", "salary"),
    ),
    KnowledgeEntry(
        doc_id="kb-80c",
        title="Section 80C Eligible Investments & Aggregate Limit",
        issuing_authority="CBDT",
        source_url="https://incometaxindia.gov.in/",
        legislation="Income-tax Act, 1961",
        section_ref="Sec 80C",
        tax_period="ALL",
        effective_from="2014-04-01",
        verification_status="verified_summary",
        content=(
            "Old Regime only: aggregate deduction up to ₹1,50,000 covering EPF, PPF, ELSS mutual funds (3-year lock-in), "
            "5-year tax-saver FD, life insurance premium, Sukanya Samriddhi, and children's tuition fees. "
            "Supporting receipts/statements are mandatory; ordinary bank transfers do not establish eligibility."
        ),
        keywords=("80c", "150000", "ppf", "elss", "epf", "lic", "tuition", "old regime"),
    ),
    KnowledgeEntry(
        doc_id="kb-80d",
        title="Section 80D Health Insurance Deduction",
        issuing_authority="CBDT",
        source_url="https://incometaxindia.gov.in/",
        legislation="Income-tax Act, 1961",
        section_ref="Sec 80D",
        tax_period="ALL",
        effective_from="2018-04-01",
        verification_status="verified_summary",
        content=(
            "Old Regime only: up to ₹25,000 for self/spouse/children (₹50,000 if senior citizen ≥60) plus an "
            "additional ₹25,000 for parents (₹50,000 if parents are senior citizens). Payments must be non-cash "
            "(except preventive health checkup within the cap up to ₹5,000)."
        ),
        keywords=("80d", "health insurance", "medical", "25000", "50000", "parents", "senior"),
    ),
    KnowledgeEntry(
        doc_id="kb-80ccd-1b",
        title="Section 80CCD(1B) Voluntary NPS Tier-1 Deduction",
        issuing_authority="CBDT / PFRDA",
        source_url="https://incometaxindia.gov.in/",
        legislation="Income-tax Act, 1961",
        section_ref="Sec 80CCD(1B)",
        tax_period="ALL",
        effective_from="2015-04-01",
        verification_status="verified_summary",
        content=(
            "Old Regime only: additional deduction up to ₹50,000 over and above the ₹1,50,000 Sec 80C limit "
            "for voluntary contributions to an NPS Tier-1 account supported by a PRAN statement."
        ),
        keywords=("80ccd(1b)", "nps", "tier 1", "50000", "pran", "pension"),
    ),
    KnowledgeEntry(
        doc_id="kb-80ccd-2",
        title="Section 80CCD(2) Employer NPS Contribution",
        issuing_authority="Ministry of Finance / CBDT",
        source_url="https://incometaxindia.gov.in/",
        legislation="Finance (No. 2) Act, 2024",
        section_ref="Sec 80CCD(2)",
        tax_period="FY 2025-26",
        effective_from="2024-04-01",
        verification_status="verified_summary",
        content=(
            "Allowed under both Old and New Regimes: employer contribution to NPS is deductible up to 14% of "
            "basic salary+DA for government employees (and 14% for private-sector employees under New Regime "
            "from FY 2024-25; 10% for private-sector employees under Old Regime)."
        ),
        keywords=("80ccd(2)", "employer nps", "14%", "10%", "new regime", "old regime"),
    ),
    KnowledgeEntry(
        doc_id="kb-hra-10-13a",
        title="House Rent Allowance Exemption (Sec 10(13A) & Rule 2A)",
        issuing_authority="CBDT",
        source_url="https://incometaxindia.gov.in/",
        legislation="Income-tax Act, 1961",
        section_ref="Sec 10(13A)",
        tax_period="ALL",
        effective_from="1961-04-01",
        verification_status="verified_summary",
        content=(
            "Old Regime only: exempt HRA is the minimum of (1) actual HRA received, (2) 50% of basic+DA in metro "
            "cities (Mumbai, Delhi, Kolkata, Chennai) or 40% elsewhere, and (3) actual rent paid minus 10% of basic+DA. "
            "Landlord PAN is required if annual rent exceeds ₹1,00,000."
        ),
        keywords=("hra", "10(13a)", "rule 2a", "rent", "metro", "landlord pan"),
    ),
    KnowledgeEntry(
        doc_id="kb-80tta-ttb",
        title="Savings & Senior Interest Deductions (Sec 80TTA / 80TTB)",
        issuing_authority="CBDT",
        source_url="https://incometaxindia.gov.in/",
        legislation="Income-tax Act, 1961",
        section_ref="Sec 80TTA / 80TTB",
        tax_period="ALL",
        effective_from="2018-04-01",
        verification_status="verified_summary",
        content=(
            "Old Regime only: Sec 80TTA allows up to ₹10,000 on savings bank interest for non-senior individuals "
            "(FD interest excluded). Sec 80TTB allows resident senior citizens (60+) up to ₹50,000 covering savings "
            "and fixed deposit interest."
        ),
        keywords=("80tta", "80ttb", "interest", "savings", "fd", "10000", "50000", "senior"),
    ),
    KnowledgeEntry(
        doc_id="kb-surcharge-cess",
        title="Surcharge Tiers, 25% Cap, Marginal Relief & 4% Cess",
        issuing_authority="Ministry of Finance / CBDT",
        source_url="https://www.incometax.gov.in/",
        legislation="Finance Act, 2025",
        section_ref="First Schedule",
        tax_period="FY 2025-26",
        effective_from="2025-04-01",
        verification_status="verified_summary",
        content=(
            "Surcharge applies on total taxable income exceeding ₹50L (10%), ₹1Cr (15%), ₹2Cr (25%), and ₹5Cr "
            "(37% under Old Regime; capped at 25% under New Regime Sec 115BAC). Surcharge marginal relief prevents "
            "extra tax+surcharge from exceeding incremental income above the threshold. Health & Education Cess is 4%."
        ),
        keywords=("surcharge", "cess", "4%", "50 lakh", "1 crore", "2 crore", "5 crore", "25%", "37%"),
    ),
    KnowledgeEntry(
        doc_id="kb-288a-288b",
        title="Statutory Rounding of Income and Tax (Sec 288A & Sec 288B)",
        issuing_authority="CBDT",
        source_url="https://www.indiacode.nic.in/",
        legislation="Income-tax Act, 1961",
        section_ref="Sec 288A / Sec 288B",
        tax_period="ALL",
        effective_from="1961-04-01",
        verification_status="verified_summary",
        content=(
            "Total taxable income (Sec 288A) and final tax payable or refundable (Sec 288B) are rounded off to "
            "the nearest multiple of ₹10: paise are ignored; if the last digit is 5 or more, round up to the next "
            "multiple of ₹10, otherwise round down."
        ),
        keywords=("rounding", "288a", "288b", "nearest 10", "multiple of ten", "paise"),
    ),
    KnowledgeEntry(
        doc_id="kb-old-slabs",
        title="Old Tax Regime Slabs by Age Bracket",
        issuing_authority="CBDT",
        source_url="https://www.incometax.gov.in/",
        legislation="Income-tax Act, 1961",
        section_ref="First Schedule",
        tax_period="ALL",
        effective_from="2019-04-01",
        verification_status="verified_summary",
        content=(
            "Old Regime slabs: below 60 (0-2.5L: 0%, 2.5-5L: 5%, 5-10L: 20%, >10L: 30%); "
            "senior citizens 60-79 (0-3L: 0%, 3-5L: 5%, 5-10L: 20%, >10L: 30%); "
            "super-senior citizens 80+ (0-5L: 0%, 5-10L: 20%, >10L: 30%)."
        ),
        keywords=("old regime", "slabs", "senior", "super senior", "60", "80", "2.5 lakh", "20%", "30%"),
    ),
    KnowledgeEntry(
        doc_id="kb-tds-reconciliation",
        title="TDS Credit Verification — Form 16 vs Form 26AS & AIS",
        issuing_authority="CBDT",
        source_url="https://www.incometax.gov.in/",
        legislation="Income-tax Act, 1961",
        section_ref="Sec 192 / Form 26AS",
        tax_period="ALL",
        effective_from="2020-04-01",
        verification_status="verified_summary",
        content=(
            "Employees should reconcile Form 16 TDS deducted across all employers against Form 26AS and AIS/TIS "
            "before filing. Discrepancies should be resolved with the deductor (revised TDS return) rather than "
            "silently assuming one figure."
        ),
        keywords=("tds", "form 16", "26as", "ais", "tis", "mismatch", "credit", "reconcile", "192"),
    ),
    KnowledgeEntry(
        doc_id="kb-ita-2025-draft",
        title="Income-tax Act, 2025 — Transition Placeholder (REQUIRES REVIEW)",
        issuing_authority="Parliament of India / CBDT (Pending Gazette Verification)",
        source_url="https://www.indiacode.nic.in/",
        legislation="Income-tax Act, 2025",
        section_ref="Tax Year 2026-27 (mapping pending)",
        tax_period="FY 2026-27",
        effective_from="2026-04-01",
        verification_status="requires_review",
        content=(
            "BLOCKED FOR AUTHORITATIVE USE: The Income-tax Act, 2025 introduces unified 'Tax Year' terminology "
            "effective 2026-04-01. Primary Gazette section mappings and Finance Act, 2026 updates cannot be "
            "verified offline in this environment. Do not cite as confirmed current statutory section text."
        ),
        keywords=("income-tax act 2025", "tax year", "fy 2026-27", "ay 2027-28", "transition"),
    ),
    KnowledgeEntry(
        doc_id="kb-unsupported-scope",
        title="Out-of-Scope Tax Topics (Capital Gains, PGBP, NRI, Foreign Assets)",
        issuing_authority="FinMind Engineering Policy",
        source_url="https://www.incometax.gov.in/",
        legislation="Phase 3 Capability Boundary",
        section_ref="Scope Matrix",
        tax_period="ALL",
        effective_from="2026-12-31",
        verification_status="verified_summary",
        content=(
            "FinMind Phase 3 explicitly blocks silent estimation for Capital Gains (Sec 111A/112/112A), Business "
            "or Profession income (PGBP/44AD/44ADA), Foreign Income/Schedule FA/DTAA, NRI/RNOR residency, and House "
            "Property loss/Sec 24(b) calculations. Consult a qualified Chartered Accountant."
        ),
        keywords=("capital gains", "business", "pgbp", "nri", "rnor", "foreign", "crypto", "dtaa", "house property", "24(b)"),
    ),
)

_BY_ID: dict[str, KnowledgeEntry] = {e.doc_id: e for e in KNOWLEDGE_MANIFEST}


def list_knowledge_manifest(*, include_unverified: bool = False, include_superseded: bool = False) -> list[dict]:
    out: list[dict] = []
    for e in KNOWLEDGE_MANIFEST:
        if not include_unverified and e.verification_status == "requires_review":
            continue
        if not include_superseded and e.verification_status == "superseded":
            continue
        out.append({**e.model_dump(), "content_checksum": e.content_checksum})
    return out


def get_knowledge_entry(doc_id: str) -> dict | None:
    e = _BY_ID.get(doc_id)
    if e is None:
        return None
    return {**e.model_dump(), "content_checksum": e.content_checksum}


def search_tax_knowledge(
    query: str,
    *,
    financial_year: str | None = None,
    legislation: str | None = None,
    include_unverified: bool = False,
    include_superseded: bool = False,
    top_k: int = 5,
) -> list[dict]:
    """Metadata-filtered deterministic lexical search over public reviewed tax knowledge.

    Note: Public knowledge only — NEVER reads private user documents or transactions.
    """
    q_tokens = {t.lower() for t in _TOKEN_RE.findall(query) if len(t) >= 2}
    if not q_tokens:
        return []
    q_low = query.strip().lower()
    scored: list[tuple[float, KnowledgeEntry]] = []

    for e in KNOWLEDGE_MANIFEST:
        if not include_unverified and e.verification_status == "requires_review":
            continue
        if not include_superseded and e.superseded_by is not None and (financial_year is None or financial_year != e.tax_period):
            # Exclude historical superseded entries unless caller explicitly asked for that tax year
            continue
        if financial_year and e.tax_period != "ALL" and e.tax_period != financial_year:
            continue
        if legislation and legislation.lower() not in e.legislation.lower():
            continue

        kw_hay = " ".join(e.keywords).lower()
        body_hay = f"{e.title} {e.section_ref} {e.legislation} {e.content}".lower()
        body_hits = sum(1 for tok in q_tokens if tok in body_hay)
        kw_hits = sum(1 for tok in q_tokens if tok in kw_hay)
        if body_hits == 0 and kw_hits == 0:
            continue
        phrase_bonus = 0.35 if q_low in body_hay else 0.0
        section_bonus = 0.25 if any(tok in e.section_ref.lower() for tok in q_tokens) else 0.0
        fy_bonus = 0.15 if financial_year and e.tax_period == financial_year else 0.0
        score = round((body_hits / len(q_tokens)) * 0.65 + (kw_hits / len(q_tokens)) * 0.35 + phrase_bonus + section_bonus + fy_bonus, 4)
        scored.append((min(score, 0.999), e))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [
        {
            "doc_id": e.doc_id,
            "title": e.title,
            "issuing_authority": e.issuing_authority,
            "source_url": e.source_url,
            "legislation": e.legislation,
            "section_ref": e.section_ref,
            "tax_period": e.tax_period,
            "effective_from": e.effective_from,
            "effective_to": e.effective_to,
            "verification_status": e.verification_status,
            "content_checksum": e.content_checksum,
            "content": e.content,
            "score": sc,
            "retrieval_mode": "keyword_public_kb",
        }
        for sc, e in scored[:top_k]
    ]
