# FinMind AI — Financial Planning & Scenario Simulation (Phase 5)

> Last updated: **2026-12-31** · Design decisions: [ADR-0006](DECISIONS/0006-financial-planning-architecture.md)
> **Disclaimer:** Decision-support scenarios only — FinMind AI does **not** guarantee investment returns, loan affordability, or future financial outcomes, and never executes transfers, loan applications, trades, or filings.

## 1. Modules (`backend/financial/planning/`)

- `models.py` — Strict Pydantic v2 contracts with `Decimal` money and epistemic provenance (`verified`, `extracted`, `user_entered`, `estimated`, `unknown`).
- `cashflow.py` — Canonical financial position: excludes internal self-transfers, nets refunds/reversals against expenses, keeps unknown cash reserves as `None`.
- `loans.py` — Fixed-rate reducing-balance EMI (handles 0% APR cleanly), full amortization schedule, prepayment savings, Avalanche vs Snowball comparison, formula-safe CSV export.
- `goals.py` — Required monthly contribution, estimated completion months, and multi-goal surplus/reserve over-allocation detection.
- `emergency_fund.py` — Runway months (`strong`, `adequate`, `low`, `critical`, `unknown`); never divides by zero.
- `scenarios.py` — Isolated baseline-vs-scenario evaluator (`mutates_records=False`) supporting salary %, new EMI, one-time purchase, recurring investment, expense reduction, income interruption, tax-saving effect, and explicit inflation adjustment.
- `recurring.py` — Deterministic merchant-normalized recurring expense/subscription/income detector (`weekly`, `monthly`, `quarterly`, `annual`, `irregular`, `discontinued`, `uncertain`) with same-day duplicate deduplication and price-increase detection.
- `projections.py` — Deterministic 30/90/180-day projections; omits `projected_balance` when opening balance is unknown.
- `insights.py` — Deduplicated proactive insight rules with SHA-256 fingerprints and cooldown windows.
- `router.py` — Authenticated `/api/planning/*` API endpoints registered in `backend/main.py`.
