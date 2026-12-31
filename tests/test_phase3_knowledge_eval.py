"""Phase 3 public tax knowledge retrieval benchmark — 52 independently specified questions.

Evaluates Recall@5, FY filtering, legislation filtering, superseded rule exclusion,
requires_review exclusion, official source URLs, and unsupported-question handling.
"""
from __future__ import annotations

from backend.financial.knowledge import search_tax_knowledge

# (query, financial_year, expected_doc_id)
BENCHMARK_52: list[tuple[str, str | None, str]] = [
    ("new regime tax slabs FY 2025-26", "FY 2025-26", "kb-115bac-fy2526"),
    ("115BAC slab rate 4 lakh to 8 lakh", "FY 2025-26", "kb-115bac-fy2526"),
    ("24 lakh 30 percent new regime slab", "FY 2025-26", "kb-115bac-fy2526"),
    ("Finance Act 2025 tax brackets", "FY 2025-26", "kb-115bac-fy2526"),
    ("FY 2024-25 new regime slabs 3 lakh 7 lakh", "FY 2024-25", "kb-115bac-fy2425"),
    ("15 lakh 30 percent historical 115BAC", "FY 2024-25", "kb-115bac-fy2425"),
    ("section 87A rebate 12 lakh", "FY 2025-26", "kb-87a-fy2526"),
    ("60000 rebate zero tax new regime", "FY 2025-26", "kb-87a-fy2526"),
    ("marginal relief above 12 lakh 87A", "FY 2025-26", "kb-87a-fy2526"),
    ("87A rebate 7 lakh 25000", "FY 2024-25", "kb-87a-fy2425"),
    ("FY 2024-25 marginal relief 87A", "FY 2024-25", "kb-87a-fy2425"),
    ("old regime 87A rebate 5 lakh 12500", None, "kb-87a-old"),
    ("standard deduction 75000 salaried employees", "FY 2025-26", "kb-std-deduction"),
    ("standard deduction 50000 old regime 16(ia)", None, "kb-std-deduction"),
    ("section 80C limit 150000", None, "kb-80c"),
    ("ELSS PPF EPF lock-in deduction", None, "kb-80c"),
    ("tuition fees life insurance 80C", None, "kb-80c"),
    ("section 80D health insurance limit 25000", None, "kb-80d"),
    ("parents senior citizen medical insurance 50000", None, "kb-80d"),
    ("preventive health checkup non-cash 80D", None, "kb-80d"),
    ("80CCD(1B) voluntary NPS Tier 1 50000", None, "kb-80ccd-1b"),
    ("PRAN statement additional NPS deduction", None, "kb-80ccd-1b"),
    ("80CCD(2) employer NPS 14% new regime", "FY 2025-26", "kb-80ccd-2"),
    ("employer NPS contribution 10% private old regime", "FY 2025-26", "kb-80ccd-2"),
    ("HRA exemption rule 2A metro 50%", None, "kb-hra-10-13a"),
    ("house rent allowance landlord PAN above 1 lakh", None, "kb-hra-10-13a"),
    ("Sec 10(13A) rent paid minus 10% basic", None, "kb-hra-10-13a"),
    ("80TTA savings interest 10000", None, "kb-80tta-ttb"),
    ("80TTB senior citizen FD interest 50000", None, "kb-80tta-ttb"),
    ("surcharge 50 lakh 1 crore 2 crore 25% cap", "FY 2025-26", "kb-surcharge-cess"),
    ("37% surcharge old regime 5 crore", "FY 2025-26", "kb-surcharge-cess"),
    ("health and education cess 4%", "FY 2025-26", "kb-surcharge-cess"),
    ("surcharge marginal relief threshold", "FY 2025-26", "kb-surcharge-cess"),
    ("Sec 288A rounding total income nearest 10", None, "kb-288a-288b"),
    ("Sec 288B tax payable multiple of ten paise", None, "kb-288a-288b"),
    ("old regime slabs below 60 2.5 lakh", None, "kb-old-slabs"),
    ("senior citizen 60 to 79 old tax slabs", None, "kb-old-slabs"),
    ("super senior citizen 80 plus 5 lakh nil", None, "kb-old-slabs"),
    ("Form 16 vs Form 26AS TDS credit reconcile", None, "kb-tds-reconciliation"),
    ("AIS TIS TDS mismatch deductor Sec 192", None, "kb-tds-reconciliation"),
    ("capital gains 111A 112A unsupported", None, "kb-unsupported-scope"),
    ("business income PGBP 44AD 44ADA", None, "kb-unsupported-scope"),
    ("foreign income Schedule FA DTAA", None, "kb-unsupported-scope"),
    ("NRI RNOR residency unsupported", None, "kb-unsupported-scope"),
    ("house property 24(b) home loan loss", None, "kb-unsupported-scope"),
    ("deduction 80C ordinary bank transfer proof", None, "kb-80c"),
    ("new regime 115BAC 12 to 16 lakh 15%", "FY 2025-26", "kb-115bac-fy2526"),
    ("16 to 20 lakh 20% slab new regime", "FY 2025-26", "kb-115bac-fy2526"),
    ("87A excludes special rate income", "FY 2025-26", "kb-87a-fy2526"),
    ("old regime 80D cash payment preventive", None, "kb-80d"),
    ("metro Mumbai Delhi Kolkata Chennai HRA", None, "kb-hra-10-13a"),
    ("NPS employer deduction both regimes", "FY 2025-26", "kb-80ccd-2"),
]


def test_knowledge_retrieval_benchmark_52_questions() -> None:
    assert len(BENCHMARK_52) >= 50
    hits_at_5 = 0
    hits_at_1 = 0
    mrr_sum = 0.0
    for q, fy, exp_id in BENCHMARK_52:
        res = search_tax_knowledge(q, financial_year=fy, top_k=5)
        ids = [r["doc_id"] for r in res]
        for r in res:
            assert r["source_url"].startswith("https://")
            assert r["content_checksum"]
        if exp_id in ids:
            hits_at_5 += 1
            rank = ids.index(exp_id) + 1
            if rank == 1:
                hits_at_1 += 1
            mrr_sum += 1.0 / rank

    recall_5 = hits_at_5 / len(BENCHMARK_52)
    mrr = mrr_sum / len(BENCHMARK_52)
    print(f"\n[PHASE3_KB_EVAL] n={len(BENCHMARK_52)} R@5={recall_5:.3f} R@1={hits_at_1/len(BENCHMARK_52):.3f} MRR={mrr:.3f}")
    assert recall_5 >= 0.90


def test_superseded_and_unverified_rules_excluded_by_default() -> None:
    # Unverified FY 2026-27 draft excluded unless include_unverified=True
    r_def = search_tax_knowledge("Income-tax Act 2025 Tax Year 2026-27")
    assert all(h["doc_id"] != "kb-ita-2025-draft" for h in r_def)
    r_opt = search_tax_knowledge("Income-tax Act 2025 Tax Year 2026-27", include_unverified=True)
    assert any(h["doc_id"] == "kb-ita-2025-draft" and h["verification_status"] == "requires_review" for h in r_opt)

    # Historical superseded FY 2024-25 excluded when querying FY 2025-26
    r_fy25 = search_tax_knowledge("new regime slabs 115BAC", financial_year="FY 2025-26")
    assert all(h["doc_id"] != "kb-115bac-fy2425" for h in r_fy25)

    # Legislation filter works
    r_leg = search_tax_knowledge("rebate 87A", legislation="Finance Act, 2025")
    assert r_leg and all("Finance Act, 2025" in h["legislation"] for h in r_leg)

    # Nonsense / out-of-domain query returns empty list
    assert search_tax_knowledge("quantum entanglement orbital mechanics") == []
