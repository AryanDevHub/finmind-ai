# ADR-0005: Phase 4 Unified Financial Agent Architecture

- **Status:** Accepted
- **Date:** 2026-12-31
- **Context:** Phase 4 replaces split chat/client-side CA routing (`backend/chatbot.py` + `web/src/lib/caAdvisor.ts`) with a single backend-controlled, stateful, evidence-grounded Financial Intelligence Agent under `backend/agent/`.

## Candidate Framework Evaluation

| Candidate | Decision | Rationale |
|---|---|---|
| **Custom typed Python state machine (`backend/agent/`)** | **ADOPTED** | Zero new dependencies, deterministic fast-path bypass without LLM calls, explicit Pydantic v2 tool contracts, native cancellation, SSE event sequencing, replayable provider mocks, and full compatibility with the offline Windows sandbox & lean Docker image. |
| **LangGraph** (`langchain-ai/langgraph`) | Deferred / Not adopted | Not installed in environment; introduces heavy LangChain transitive tree and checkpoint boilerplate not needed for a single-agent bounded workflow. Re-evaluate only if cyclic human-in-the-loop branching outgrows `state.py` / `runtime.py`. |
| **PydanticAI** (`pydantic/pydantic-ai`) | Deferred / Not adopted | Not installed in environment; overlaps directly with our existing Pydantic v2 + `GroqLLM` tool registry. Avoid overlapping agent frameworks (`GEMINI.md` Rule #3). |

## Model Provider Decision

- **Default external provider:** Groq (`openai/gpt-oss-120b` via `LLM_MODEL` env var) behind a lightweight `ModelProvider` Protocol (`backend/agent/providers/`).
- **Capability flags:** Explicit `supports_tools`, `supports_structured_output`, `supports_streaming`, `supports_parallel_calls`, `max_context_tokens`. No hardcoded assumption that every Groq model accepts `reasoning_effort`.
- **Privacy & offline boundary:**
  - `DOCUMENT_EXTERNAL_LLM_ENABLED=false` stays enforced: raw private financial documents are **never** sent to Groq or any external model provider.
  - Deterministic **FAST PATH** and deterministic tax/budget/profile tools execute completely without calling any external LLM.
  - `AGENT_V2_PRIVATE_DATA_ENABLED` defaults to `false` as a fail-closed gate until live PostgreSQL/Redis, `finmind_agent_ro` role isolation, and pool-cleanup integration tests actually pass.

## Key Architectural Decisions

1. **Three adaptive execution modes:**
   - `FAST_PATH`: Deterministic, zero-LLM parameterized services for exact single-step queries (monthly spend, budget status, flagged count, top category). Guarded so multi-intent/complex prompts never get hijacked.
   - `STANDARD`: Controlled LLM tool calling with typed registry, bounded retries, and verification.
   - `COMPLEX_WORKFLOW`: Explicit task decomposition with dependency-aware read-only parallel subtasks (e.g., Form 16 vs 26AS TDS audit + ledger comparison + regime/cashflow implications).
2. **Backend-enforced identity & least privilege:** `ExecutionContext` injects `user_id`, `role`, `tz_name`, `active_fy`, and `cancel_event` strictly from server authentication. Model arguments can never set user/tenant IDs, roles, storage paths, DB sessions, or network URLs.
3. **Deterministic verification layer (`verifier.py`):** Validates every tool outcome, numeric claim grounding against tool outputs, citation ID existence & tenant match, financial-year consistency, tax rule activation status (`requires_review` blocked), conflicts, and unsupported scenarios. Never relies on "asking the same LLM if it's right".
4. **4-domain RAG separation:** (A) Structured SQL/deterministic services, (B) Private tenant documents (`retrieve_evidence_chunks`), (C) Public versioned tax KB (`search_tax_knowledge`), (D) Conversation memory (context only — never independent financial evidence).
5. **Typed SSE streaming protocol (`streaming.py`):** `run_started`, `tool_started`, `tool_completed`, `tool_failed`, `clarification_required`, `evidence_available`, `response_delta`, `response_completed`, `run_cancelled`, `run_failed` with monotonic `seq` IDs and explicit verification before completion.
6. **Zero fabricated traces or responses:** Only genuinely executed tool calls appear in `tool_trace` / `tool_executions`. Unavailable providers or dependencies return explicit terminal error statuses.
