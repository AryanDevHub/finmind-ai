# ADR-0001: V2 Engineering Contract and `GEMINI.md` Scope Reconciliation

- **Status:** Accepted
- **Date:** 2026-12-31
- **Decision Makers:** Principal Architect / Repository Owner

## Context

The previous `GEMINI.md` ("FinMind AI — Frontend Engineering Rules") was written for an earlier milestone focused on UI polish and Phase 3/6 data engineering integration. It imposed two constraints that conflict with evolving FinMind AI into a cohesive V2 financial intelligence platform:

1. **Outdated scope ban:** It forbade modifying `ml_models/`, `frontend/`, `scripts/`, `Dockerfile.backend`, `Dockerfile.frontend`, `web/Dockerfile`, and `render.yaml`, and excluded core backend modules such as `backend/auth.py`, `backend/database.py`, `backend/encryption.py`, `backend/chatbot.py`, `backend/rag.py`, `backend/sql_guard.py`, and `backend/aa_client.py`.
2. **Design-token drift:** It listed single dark-only hex tokens (`#09090B`, `#0C0C0E`, `#121215`, `#1F1F23`), whereas the shipped app (`web/src/index.css`) implements a dual light/dark theme (`#F3F5F4`/`#FFFFFF`/`#0F291E` light and `#0B1115`/`#131B21`/`#34D399` dark).

Additionally, inspecting the repository surfaced three baseline discrepancies between `README.md` and actual code:

- `README.md` links to `docs/MODEL_CARD.md`, which did not exist prior to this ADR.
- `README.md` reports `53` Vitest tests; the actual suite currently contains `54` passing tests.
- The AI CA, Document Vault, and FY 2025–26 Tax Engine (`web/src/lib/docVault.ts`, `taxEngine.ts`, `caAdvisor.ts`) are purely client-side (`localStorage`) modules with regex extraction and pre-populated sample documents — not yet server-persisted, encrypted, tenant-isolated, or backed by verified backend extraction/reconciliation.

## Decision

1. Update `GEMINI.md` to govern the full-stack V2 evolutionary scope across `backend/`, `alembic/versions/`, `web/`, `ml_models/`, `data_engineering/`, `tests/`, Docker/CI configs, and `docs/`.
2. Keep the legacy Streamlit frontend (`frontend/`, `Dockerfile.frontend`) frozen by default unless explicitly targeted for maintenance or removal.
3. Preserve all existing API routes, auth flows, database migrations, Account Aggregator contracts, and RAG/SQL Guard behavior unless changed by a dedicated ADR.
4. Reconcile the documented visual design system in `GEMINI.md` with the actual shipped dual-theme CSS variables in `web/src/index.css`, while enforcing the anti-slop precision fintech standards.
5. Adopt the permanent documentation suite under `docs/` and the strict 7-state feature tracking taxonomy (`NOT_STARTED`, `IN_PROGRESS`, `IMPLEMENTED`, `TESTED`, `RUNTIME_VERIFIED`, `DEPLOYED`, `BLOCKED`).
6. Gate all future V2 work into discrete phases; do not automatically start the next phase without explicit approval.

## Consequences

- Future phases can lawfully harden `backend/auth.py` (RBAC/admin authz for DE endpoints), `backend/encryption.py` (decoupled/versioned DEK), `ml_models/train_ieee.py` (investigating `best_iteration: 1` early stopping), and build backend-backed Document Vault / Tax / Reconciliation services.
- Every protected change retains traceability through ADRs and phase reports.
