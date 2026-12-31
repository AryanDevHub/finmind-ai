# ADR-0006: Phase 5 Financial Planning, Scenario Simulation & Proactive Intelligence

- **Status:** Accepted
- **Date:** 2026-12-31
- **Context:** Phase 5 transforms FinMind from reactive analytics into an evidence-grounded, deterministic financial decision-support system while extending the existing Phase 4 Unified Agent (never creating a separate chatbot) and reusing existing Phase 1–3 services.

## Key Architectural Decisions

1. **Zero-dependency pure-`Decimal` planning engine (`backend/financial/planning/`):**
   - Modules: `models.py`, `cashflow.py`, `loans.py`, `goals.py`, `emergency_fund.py`, `scenarios.py`, `recurring.py`, `projections.py`, `insights.py`, `router.py`.
   - Zero new Python dependencies needed; `Decimal` + `ROUND_HALF_UP` handles EMI, amortization, goal funding, emergency reserve runway, debt snowball/avalanche comparison, cashflow projections, recurring pattern detection, and proactive insights.
2. **Epistemic provenance:** Every input and metric distinguishes `verified`, `extracted`, `user_entered`, `estimated`, and `unknown`. Missing account balances remain `None` — projections emit **net cashflow** instead of fabricating account balances. Internal account transfers and refunds/reversals are handled explicitly and excluded from income/consumption totals.
3. **Isolated scenario simulation:** Scenarios operate strictly on deep copies (`mutates_records=False`) supporting single or combined deltas (salary change, new EMI, one-time purchase, loan prepayment, recurring investment, expense reduction, income interruption, tax-saving commitment) and never promise investment returns or guarantee affordability.
4. **Deterministic recurring & proactive insight rules (no continuous background LLM):**
   - Recurring detection uses merchant normalization, direction, amount similarity (`<=15%` tolerance or exact), date intervals (monthly/quarterly/annual), and occurrence count. Predictions never masquerade as completed transactions.
   - Insights use stable SHA-256 fingerprints for deduplication, cooldown windows, severity thresholds, dismissal/snooze/resolution, and automatic reopening only when materially new evidence changes the impact.
5. **Additive DB schema (Alembic `0008_phase5_planning`):** `financial_goals`, `recurring_transaction_patterns`, `loan_profiles`, `saved_financial_scenarios`, `financial_insights`, and `notification_preferences` (all tenant-isolated with `REVOKE ALL` from `finmind_agent_ro`).
6. **Unified Agent extension:** Adds 11 non-redundant read-only planning tools to `backend/agent/tools/catalog.py` (total **42 tools**) — preserving `AGENT_V2_PRIVATE_DATA_ENABLED=false`, `DOCS_REAL_UPLOADS_ENABLED=false`, `DOCUMENT_EXTERNAL_LLM_ENABLED=false`, and `DE_EXECUTION_ENABLED=false`.
7. **Dual-view React UI (`PlanningWorkspace.tsx`):** Integrated directly into FinMind's navigation with dual light/dark tokens, `JetBrains Mono` `.num` formatting, accessible tables, and honest empty/incomplete/unavailable states.
