"""generate_phase2_1_holdout.py — Frozen 32-document unseen holdout corpus for honest Phase 2.1 evaluation.

Covers alternative layouts, varied labels, irregular tables, multi-employer, missing fields,
conflicting values, FY 2023-24/2024-25/2025-26, multiple values near same label, ambiguous TDS,
scanned/rotated pages, and unusual Indian number formatting (`Rs 45,000/-`, `₹1,23,45,678.90`, `(₹2,500)`).

DO NOT tune expected outputs to pass tests.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tests.fixtures.generate_phase2_corpus import SyntheticFixture, WATERMARK, build_pdf


def build_holdout_fixtures() -> list[SyntheticFixture]:
    out: list[SyntheticFixture] = []

    # 1. Alternative Form 16 labels & multi-value proximity (6)
    out.append(SyntheticFixture(
        "ho_f16_alt_1.pdf", ".pdf",
        build_pdf([[
            WATERMARK,
            "Certificate under Section 203 | Form No. 16 | Part B",
            "AY 2026-27 (Prev: AY 2025-26)",
            "Deductor: Horizon Fintech Pvt Ltd",
            "Salary u/s 17(1): ₹16,50,000/-",
            "Standard Deduction u/s 16(ia): ₹75,000/-",
            "Total Tax Deducted: INR 1,62,400.00",
        ]], compress=True),
        "form16", "FY 2025-26",
        {"gross_salary": 1650000.0, "standard_deduction": 75000.0, "tds_deducted": 162400.0},
    ))
    out.append(SyntheticFixture(
        "ho_f16_crore_fmt.pdf", ".pdf",
        build_pdf([[
            WATERMARK,
            "FORM 16 — Part A & B",
            "Financial Year: 2025-26",
            "Gross Salary: ₹1,23,45,678.90",
            "Total TDS Deposited: ₹32,10,500.00",
        ]]),
        "form16", "FY 2025-26",
        {"gross_salary": 12345678.90, "tds_deducted": 3210500.0},
    ))
    out.append(SyntheticFixture(
        "ho_f16_prev_fy2324.pdf", ".pdf",
        build_pdf([[
            WATERMARK,
            "Form No. 16 - Certificate under Section 203",
            "Financial Year: 2023-24",
            "Gross Salary: Rs. 11,00,000",
            "Standard Deduction: Rs. 50,000",
            "Total TDS Deducted: Rs. 78,000",
        ]]),
        "form16", "FY 2023-24",
        {"gross_salary": 1100000.0, "standard_deduction": 50000.0, "tds_deducted": 78000.0},
    ))
    out.append(SyntheticFixture(
        "ho_f16_conflicting_fy.pdf", ".pdf",
        build_pdf([[
            WATERMARK,
            "Form 16 | FY 2024-25 revised summary for FY 2025-26",
            "Gross Salary: Rs. 14,00,000",
            "Total TDS Deducted: Rs. 1,10,000",
        ]]),
        "form16", "FY 2024-25",
        {"gross_salary": 1400000.0, "tds_deducted": 110000.0},
        expect_validation_warning=True,
    ))
    out.append(SyntheticFixture(
        "ho_f16_missing_salary.pdf", ".pdf",
        build_pdf([[
            WATERMARK,
            "Form 16 Part A Only",
            "FY 2025-26",
            "Employer Name: Partial Corp",
            "TDS Deducted & Deposited: Rs. 88,500",
        ]]),
        "form16", "FY 2025-26",
        {"tds_deducted": 88500.0},
    ))
    out.append(SyntheticFixture(
        "ho_f16_employer_two.pdf", ".pdf",
        build_pdf([[
            WATERMARK,
            "Form 16 | Part B | FY 2025-26",
            "Employer Name: SecondEmployer Consulting",
            "Total Salary: Rs 7,45,000",
            "TDS Deducted: Rs 24,500",
        ]]),
        "form16", "FY 2025-26",
        {"gross_salary": 745000.0, "tds_deducted": 24500.0},
    ))

    # 2. Ambiguous / alternate AIS & 26AS (6)
    for idx, (doc_txt, exp_type, fy, exp_amt) in enumerate([
        ("Annual Information Statement (AIS)\nFY 2025-26\nTDS Reported (Part B): Rs. 1,62,400\nInterest Income: Rs. 14,250", "ais_tis", "FY 2025-26", {"tds_deducted": 162400.0, "interest_income": 14250.0}),
        ("Taxpayer Information Summary (TIS)\nFY 2024-25\nDividend Income: Rs. 6,750\nSavings Interest: Rs. 8,100", "ais_tis", "FY 2024-25", {"dividend_income": 6750.0, "interest_income": 8100.0}),
        ("AIS Summary | FY 2025-26\nTDS Credit: INR 88,500\nEquity Dividend: INR 3,200", "ais_tis", "FY 2025-26", {"tds_deducted": 88500.0, "dividend_income": 3200.0}),
        ("Form 26AS TRACES\nFY 2025-26\nTotal Tax Deducted: Rs. 1,86,900\nAmount Paid/Credited: Rs. 23,95,000", "form26as", "FY 2025-26", {"tds_deducted": 186900.0, "gross_salary": 2395000.0}),
        ("Form 26AS Tax Credit Statement\nFY 2023-24\nTDS Deposited: Rs. 78,000", "form26as", "FY 2023-24", {"tds_deducted": 78000.0}),
        ("AIS / TIS Ambiguous Draft\nFY 2025-26\nGross TDS Estimate: Rs. 15,000", "ais_tis", "FY 2025-26", {}),
    ], start=1):
        out.append(SyntheticFixture(f"ho_tax_{idx}.txt", ".txt", f"{WATERMARK}\n{doc_txt}\n".encode("utf-8"), exp_type, fy, exp_amt))

    # 3. Irregular bank statements & CSVs (6)
    out.append(SyntheticFixture(
        "ho_bank_irregular_spaces.pdf", ".pdf",
        build_pdf([[
            WATERMARK,
            "Statement of Account | IFSC: HDFC0000001 | FY 2025-26",
            "Opening Balance: Rs. 1,00,000",
            "Date    Narration    Ref    Debit    Credit",
            "2025-09-01    Salary    S1    0    95000",
            "2025-09-05    ATM    A1    12000    0",
            "Closing Balance: Rs. 1,83,000",
        ]]),
        "bank_statement", "FY 2025-26",
        {"opening_balance": 100000.0, "closing_balance": 183000.0, "total_credits": 95000.0, "total_debits": 12000.0},
    ))
    out.append(SyntheticFixture(
        "ho_bank_off_by_1000.pdf", ".pdf",
        build_pdf([[
            WATERMARK,
            "Bank Statement | FY 2025-26",
            "Opening Balance: Rs. 20,000",
            "Date | Narration | Ref | Debit | Credit",
            "2025-10-01 | Credit | C1 | 0 | 30000",
            "2025-10-02 | Bill | B1 | 5000 | 0",
            "Closing Balance: Rs. 44,000",
        ]]),
        "bank_statement", "FY 2025-26",
        {"opening_balance": 20000.0, "closing_balance": 44000.0, "total_credits": 30000.0, "total_debits": 5000.0},
        expect_validation_warning=True,
    ))
    out.append(SyntheticFixture(
        "ho_csv_desc_cr.csv", ".csv",
        b"Date,Description,Credit Card Ref,Withdrawal,Deposit\n2025-08-01,Bonus,R1,0,50000\n2025-08-03,Grocery,R2,4500,0\n",
        "csv_statement", None, {"total_debits": 4500.0, "total_credits": 50000.0},
    ))
    out.append(SyntheticFixture(
        "ho_csv_paren_neg.csv", ".csv",
        b"Date,Narration,Ref,Amount\n2025-07-01,Salary,P1,80000\n2025-07-02,Reversal,P2,(2500)\n",
        "csv_statement", None, {"total_debits": 2500.0, "total_credits": 80000.0},
    ))
    out.append(SyntheticFixture(
        "ho_csv_quoted.csv", ".csv",
        b'Date,Narration,Ref,Debit,Credit\n2025-06-01,"Payment, Metro Mart",Q1,1250.75,0\n2025-06-02,"Refund, Store",Q2,0,250.75\n',
        "csv_statement", None, {"total_debits": 1250.75, "total_credits": 250.75},
    ))
    out.append(SyntheticFixture(
        "ho_csv_dup_utr.csv", ".csv",
        b"Date,Narration,UTR,Debit,Credit\n2025-05-01,UPI1,SAME99,1000,0\n2025-05-01,UPI2,SAME99,1000,0\n",
        "csv_statement", None, {"total_debits": 2000.0, "total_credits": 0.0},
        expect_validation_warning=True,
    ))

    # 4. Salary slips (4)
    for idx, (fy, gross, basic, hra, tds, net, warn) in enumerate([
        ("FY 2025-26", 180000, 90000, 36000, 21000, 152000, False),
        ("FY 2025-26", 95000, 47500, 19000, 4000, 86000, False),
        ("FY 2024-25", 130000, 65000, 26000, 11000, 112000, False),
        ("FY 2025-26", 80000, 60000, 30000, 2000, 72000, True),
    ], start=1):
        lines = [
            WATERMARK,
            "PAYSLIP - Payroll Statement",
            f"FY {fy[3:]}",
            f"Gross Pay: Rs. {gross:,}",
            f"Basic Pay: Rs. {basic:,}",
            f"House Rent Allowance: Rs. {hra:,}",
            f"TDS: Rs. {tds:,}",
            f"Net Salary: Rs. {net:,}",
        ]
        out.append(SyntheticFixture(f"ho_payslip_{idx}.pdf", ".pdf", build_pdf([lines], compress=True), "salary_slip", fy, {"gross_salary": float(gross), "basic_salary": float(basic), "hra_received": float(hra), "tds_deducted": float(tds), "net_salary": float(net)}, expect_validation_warning=warn))

    # 5. Tier 2 varied docs (5)
    out.append(SyntheticFixture("ho_rent_alt.txt", ".txt", f"{WATERMARK}\nHouse Rent Receipt\nFY 2025-26\nLandlord: Demo Owner\nMonthly Rent: Rs. 30,000\nTotal Rent Paid: Rs. 3,60,000\n".encode("utf-8"), "rent_receipt", "FY 2025-26", {"monthly_rent": 30000.0, "annual_rent": 360000.0}))
    out.append(SyntheticFixture("ho_80d_alt.txt", ".txt", f"{WATERMARK}\nMediclaim Policy Receipt (80D)\nFY 2025-26\nPremium Paid: Rs. 24,500\n".encode("utf-8"), "health_insurance_receipt", "FY 2025-26", {"deduction_80d": 24500.0}))
    out.append(SyntheticFixture("ho_nps_alt.txt", ".txt", f"{WATERMARK}\nNPS Tier 1 Contribution Statement\nFY 2025-26\nNPS Tier-1: Rs. 45,000\n".encode("utf-8"), "investment_proof", "FY 2025-26", {"nps_80ccd1b": 45000.0}))
    out.append(SyntheticFixture("ho_inv_alt.pdf", ".pdf", build_pdf([[WATERMARK, "GST Invoice #991", "FY 2025-26", "IGST: Rs. 5,400", "Amount Payable: Rs. 35,400"]]), "invoice", "FY 2025-26", {"gst_amount": 5400.0, "invoice_total": 35400.0}))
    out.append(SyntheticFixture("ho_inv_missing_gst.txt", ".txt", f"{WATERMARK}\nInvoice Number: INV-77\nFY 2025-26\nTotal Amount: Rs. 9,500\n".encode("utf-8"), "invoice", "FY 2025-26", {"invoice_total": 9500.0}))

    # 6. Scanned, rotated, encrypted, corrupted, unsupported (5)
    out.append(SyntheticFixture("ho_scan_1.pdf", ".pdf", build_pdf([[]], image_only=True), "uncertain", None, {}, expect_scanned=True))
    out.append(SyntheticFixture("ho_scan_rot180.pdf", ".pdf", build_pdf([[]], image_only=True, rotate=180), "uncertain", None, {}, expect_scanned=True))
    out.append(SyntheticFixture("ho_encrypted.pdf", ".pdf", build_pdf([[WATERMARK]], encrypted=True), "unsupported", None, {}, expect_encrypted=True))
    out.append(SyntheticFixture("ho_corrupt.pdf", ".pdf", b"%PDF-1.4\nbroken", "unsupported", None, {}, expect_corrupted=True))
    out.append(SyntheticFixture("ho_unsupported_lyrics.txt", ".txt", b"Song Lyrics\nWalking in the sunshine with my guitar.", "unsupported", None, {}))

    return out


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "holdout_phase2_1"
    out_dir.mkdir(parents=True, exist_ok=True)
    fixtures = build_holdout_fixtures()
    manifest: list[dict[str, Any]] = []
    for fx in fixtures:
        (out_dir / fx.name).write_bytes(fx.data)
        manifest.append({
            "name": fx.name,
            "extension": fx.extension,
            "expected_doc_type": fx.expected_doc_type,
            "expected_fy": fx.expected_fy,
            "expected_amounts": fx.expected_amounts,
            "expect_corrupted": fx.expect_corrupted,
            "expect_encrypted": fx.expect_encrypted,
            "expect_scanned": fx.expect_scanned,
            "expect_validation_warning": fx.expect_validation_warning,
        })
    (out_dir / "expected_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Generated {len(fixtures)} frozen holdout fixtures in {out_dir}")


if __name__ == "__main__":
    main()
