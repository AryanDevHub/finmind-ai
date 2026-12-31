# FinMind AI — Deterministic Tax Engine (Phase 3)

> Last updated: **2026-12-31** · Design decisions: [ADR-0004](DECISIONS/0004-tax-engine-and-knowledge-architecture.md)
> **Disclaimer:** Decision-support only — NOT a filed income tax return, official government document, or certified Chartered Accountant opinion. Qualified CA sign-off has **not** occurred.

## 1. Supported Financial Scope & Capability Matrix

| Capability | Status | Reference |
|---|---|---|
| Resident individual salaried income (single or multi-employer) | `SUPPORTED` | Sec 15–17 |
| Basic savings & FD interest income | `SUPPORTED` | Sec 56(2), 80TTA/80TTB |
| New Regime (Sec 115BAC) vs Old Regime comparison | `SUPPORTED` | Finance Act 2024 / 2025 |
| Core Chapter VI-A deductions (`80C`, `80D` self+parents, `80CCD(1B)`, `80TTA/80TTB`) | `SUPPORTED` | Old Regime only |
| TDS credit reconciliation (Form 16 vs 26AS / AIS) | `SUPPORTED` | Phase 2 reconciler |
| HRA exemption (`Sec 10(13A)`, Rule 2A 3-limb minimum) | `PARTIALLY_SUPPORTED` | Needs basic, HRA, rent & metro flag |
| Employer NPS (`Sec 80CCD(2)`) | `PARTIALLY_SUPPORTED` | Needs basic salary & employer sector |
| `FY 2026-27` (`AY 2027-28`) — Income-tax Act, 2025 | `REQUIRES_REVIEW` | Primary Gazette verification `BLOCKED` offline |
| Capital gains (`STCG`/`LTCG`, `111A`/`112`/`112A`) | `UNSUPPORTED` | Blocked — no silent estimation |
| Business / Profession (`PGBP`, `44AD`/`44ADA`) | `UNSUPPORTED` | Blocked — no silent estimation |
| Foreign income / assets (`Schedule FA` / `DTAA`) | `UNSUPPORTED` | Blocked — no silent estimation |
| NRI / RNOR / ambiguous residency | `UNSUPPORTED` | Blocked — no silent estimation |
| House property income/loss (`Sec 22–27`, `Sec 24(b)`) | `UNSUPPORTED` | Blocked — no silent estimation |

## 2. Rule Packages & Rounding

- **`FY 2025-26` (`in-ind-fy2025-26` v`2025.1.0`, `active`):** New slabs `0-4-8-12-16-20-24L` (`0/5/10/15/20/25/30%`), std ded `₹75,000`, Sec 87A rebate max `₹60,000` up to `₹12,00,000` + marginal relief, surcharge `10/15/25%` (capped at `25%`) + marginal relief, `4%` H&E cess.
- **`FY 2024-25` (`in-ind-fy2024-25` v`2024.2.0`, `historical`):** New slabs `0-3-7-10-12-15L` (`0/5/10/15/20/30%`), std ded `₹75,000`, Sec 87A rebate max `₹25,000` up to `₹7,00,000` + marginal relief.
- **`FY 2026-27` (`in-ind-fy2026-27-draft` v`2026.0.0-review`, `requires_review`):** Raises `PermissionError` / HTTP `409` unless explicitly opted in for review preview.
- **Rounding:** Statutory **Sec 288A** (taxable income) and **Sec 288B** (final tax payable/refundable) rounded to nearest `₹10` (paise dropped; `>=5` up, `<5` down).

## 3. API Contracts (`/api/financial/*` — Phase 4 Ready)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/financial/tax/capabilities` | Machine-readable capability matrix |
| `GET` | `/api/financial/tax/periods` | Versioned rule packages & verification status |
| `GET` | `/api/financial/profile` | Evidence-grounded canonical profile + conflicts + reconciliation findings |
| `POST` | `/api/financial/profile/validate` | Completeness & unsupported-scope check |
| `POST` | `/api/financial/tax/calculate` | Single-regime `Decimal` calculation (optional history snapshot) |
| `POST` | `/api/financial/tax/compare` | New vs Old comparison on identical facts & FY |
| `POST` | `/api/financial/tax/eligibility` | 6-state deduction eligibility with legal references |
| `POST` | `/api/financial/tax/gaps` | Deduction headroom & missing-evidence items |
| `POST` | `/api/financial/tax/simulate` | Isolated what-if scenario (never mutates profile) |
| `POST` | `/api/financial/tax/knowledge/search` | Metadata-filtered public tax knowledge search |
| `GET` | `/api/financial/tax/knowledge/{doc_id}` | Single knowledge entry + SHA-256 checksum |
| `GET` | `/api/financial/tax/history` | Tenant-scoped saved calculation snapshots |
| `POST` | `/api/financial/tax/audit-pack` | Downloadable formula-safe CSV or JSON audit pack |
