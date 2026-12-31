# ADR-0010: Release Validation, Verification Tiers & Safety-Gate Architecture

- **Status:** Accepted
- **Date:** 2026-12-31
- **Phase:** Phase 9 — Integrated Evaluation, Observability, Security & Release Reliability

## Context

FinMind AI accumulated substantial V2 implementation across Phases 0–8 (documents, deterministic tax engine, unified 44-tool agent, planning engine, fraud ML lifecycle, PySpark Medallion pipeline, and code-split React frontend). Earlier phases repeatedly received `CONDITIONAL PASS` because mocked unit tests, offline DDL checks, live database integration, live LLM evaluations, and browser QA were easy to conflate.

In Phase 9, live Docker Desktop PostgreSQL 16.15 (`pgvector 0.8.7`) and Redis 7 became available on the Windows host alongside a working `GROQ_API_KEY` in local `.env`. At the same time, container image builds (`docker build`), mature PDF/OCR wheels, Playwright/axe/Lighthouse, and `pip-audit` remained blocked or unavailable locally.

## Decision

1. **Strict feature freeze during release validation:** Only integration repairs, security fixes, correctness fixes, performance optimizations (e.g., domain-scoped agent tool-schema filtering), test infrastructure, observability, and documentation updates are permitted.
2. **Explicit verification tier separation:** Every capability must be reported with its actual verification tier:
   - `UNIT_TESTED` — pure logic, mocked adapters, or offline DDL.
   - `INTEGRATION_VERIFIED` — executed against real PostgreSQL 16 / `pgvector 0.8.7` / Redis 7 (isolated test DB `finmind_test` and Redis `db15`, never touching app DB `finmind` or Redis `db0`).
   - `RUNTIME_VERIFIED` — real runtime execution (e.g., real IEEE-CIS batch, PySpark tests, live Groq API calls, live headless/webview browser QA).
   - `BLOCKED` — dependency, network, TLS proxy, or external review missing; never marked passing.
3. **Three distinct release profiles:**
   - **Profile A:** Public Synthetic Portfolio Demonstration.
   - **Profile B:** Local Developer Integration Environment.
   - **Profile C:** Authenticated Private-Data Financial Application.
4. **Fail-closed default safety gates:** All four gates remain `False` by default in `backend/settings.py`:
   - `AGENT_V2_PRIVATE_DATA_ENABLED=false`
   - `DOCS_REAL_UPLOADS_ENABLED=false`
   - `DOCUMENT_EXTERNAL_LLM_ENABLED=false`
   - `DE_EXECUTION_ENABLED=false`
5. **Isolated DE worker boundary:** Replaced the `COPY backend/` pattern in `Dockerfile.data-engineering` with a standalone `data_engineering/worker.py` (`de_celery_app` listening on `-Q data_engineering`), eliminating import-time crashes from `ml_models`/`fastapi`/`torch` inside `backend/tasks.py`.
6. **Domain-scoped agent tool export:** Narrowed `openai_tools` exported per LLM turn via `_select_tool_names_for_decision()` in `backend/agent/runtime.py` while keeping lightweight cross-domain read tools available, addressing measured prompt-schema bloat (`60,483` chars across 44 tools, with 6 tax calc schemas alone accounting for `35,666` chars).
7. **Five independent go/no-go verdicts:** Phase 9 does not issue a single blanket pass/fail. It reports separate decisions for Public Synthetic Demo, Authenticated Private-Data App, Live AI Agent, V2 Fraud Model promotion, and Data Engineering execution.

## Consequences

- Prevents overclaiming production readiness when individual dependencies (TLS-blocked Docker Hub, OCR wheels, CA sign-off, Redis V2 Lua parity) are still incomplete.
- Preserves app DB `finmind` (`0002_bank_sync_rls`) and Redis `db0` untouched during all integration validation.
- Keeps operational cost at `$0` using local/free tooling (no paid cloud infrastructure provisioned).

## Alternatives Rejected

- **Single global `PASS` badge after running unit tests:** Rejected — hides live DB/LLM/browser/CVE gaps.
- **Disabling TLS verification for `docker build`:** Rejected — violates security contract (`GEMINI.md`).
- **Mounting Docker socket into API container for DE jobs:** Rejected — severe privilege-escalation boundary violation.
- **Enabling all 4 safety gates globally to simplify testing:** Rejected — tests enable gates strictly in isolated fixtures.
