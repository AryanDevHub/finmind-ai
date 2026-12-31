# FinMind AI — V2 Authoritative Roadmap (Phases 0–10)

> **Principle:** Incremental evolution over greenfield rewrite. One phase at a time; each phase ends with actual tests, security review, updated docs, and an explicit GO / NO-GO gate. No paid cloud infrastructure is activated without explicit approval.
>
> **Authoritative Sequence Restored:** Phase 1.1 (2026-12-31). Do not reorder phases without an approved ADR.

## Approved Phase Sequence

| Phase | Name | Primary Outcome | Status |
|---|---|---|---|
| **Phase 0** | Repository Audit and Engineering Baseline | Verified repo audit, reconciled `GEMINI.md`, permanent `docs/` contract & ADR-0001 | `IMPLEMENTED` |
| **Phase 1** | Security, Correctness and Architectural Repairs | RBAC (`users.role`), `audit_logs`, versioned encryption, CSRF, security headers, redacting JSON logging, zero Tax/CA fabrication, scoped browser vault, `DE_EXECUTION_ENABLED=false` boundary | `IMPLEMENTED` (`UNIT_TESTED`; integration `BLOCKED` locally) |
| **Phase 1.1** | Independent Runtime Verification and Security Closure | Independent diff review, fail-closed `prod` `ENCRYPTION_KEY`, `login()` query-cache clear, `403` vs `503` UI clarity, real authenticated uploads disabled until Phase 2, `test_phase1_1_integration.py` + CI migration/audit workflow, roadmap reconciliation | `IMPLEMENTED` (`UNIT_TESTED`; Postgres/Redis & CVE scans `BLOCKED` locally) |
| **Phase 2** | Intelligent Document Processing and Financial Evidence Vault | Encrypted backend storage, validation, tiered PDF/CSV/TXT parser + honest OCR boundary, 10 Tier 1/2 types, structured extraction w/ evidence, reconciler, table-preserving retrieval, Alembic `0005`, `/api/documents/*`, 3-pane React workspace, 57-fixture eval suite | `IMPLEMENTED` (`UNIT_TESTED`; OCR & Postgres/Redis integration `BLOCKED` locally) |
| **Phase 3** | Versioned Financial Knowledge Base and Deterministic Tax Engine | Versioned FY 2025–26 backend `Decimal` tax engine (Old vs New Sec 115BAC slabs, 87A marginal relief, surcharge, HRA, Chapter VI-A, age brackets) + deterministic reconciliation & citation engine | `NOT_STARTED` |
| **Phase 4** | Advanced Unified Financial AI Agent | Grounded multi-tool agent (SQL Guard + transaction RAG + Document Vault RAG + deterministic tax/reconciliation tools), prompt-injection resistance, privacy opt-in gate before external LLM egress | `NOT_STARTED` |
| **Phase 5** | Financial Planning and Proactive Intelligence | Deterministic "what-if" cashflow/tax/budget decision simulator, proactive anomaly/issue alerts, goal tracking | `NOT_STARTED` |
| **Phase 6** | Fraud Detection and ML Engineering | Diagnose `best_iteration: 1` in `ml_models/train_ieee.py`, expand real-data/drift benchmarks, calibration monitoring (ECE/Brier), attack-family recall improvements | `NOT_STARTED` |
| **Phase 7** | Data Engineering and Warehouse Reliability | Permanent Spark execution boundary repair (replacing temporary `DE_EXECUTION_ENABLED=false` mitigation), Postgres DW integration verification, admin/tenant-safe analytics separation | `NOT_STARTED` |
| **Phase 8** | Professional Product Design and UX | Cohesive dual-theme polish, frontend code-splitting (resolve >900 kB Vite chunk warning), WCAG AA accessibility & responsive verification | `NOT_STARTED` |
| **Phase 9** | Evaluation, Observability and Reliability | Golden-set AI/RAG eval harness, structured tracing/metrics, SLOs, timeout/retry/graceful-degradation testing, non-owner runtime DB role & `FORCE RLS` verification | `NOT_STARTED` |
| **Phase 10** | Deployment and Professional Portfolio Release | Docker Compose runtime verification (all profiles), reproducible locked dependencies, online CVE scans clean, release runbook & final documentation | `NOT_STARTED` |

## Out-of-Scope (Explicitly Prohibited)

- Real money transfers, UPI payments, or live bank payment blocking.
- Automated trading or brokerage execution.
- Actual Income Tax Return (ITR) e-filing or government portal submission.
- Mandatory paid cloud services (Azure Databricks, ADF, paid Render workers) without explicit approval.
- Sending real sensitive documents to external LLM APIs without explicit consent.

## Next Feature Phase

**Phase 2 — Intelligent Document Processing and Financial Evidence Vault** (do not start automatically). Before any production release, execute [CI](../.github/workflows/ci.yml) or local Docker Postgres/Redis to clear the `INTEGRATION_VERIFIED` and online CVE-scan blockers from Phase 1.1.
