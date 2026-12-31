# FinMind AI — Unified Agent Architecture (Phase 4)

> Last updated: **2026-12-31** · Design decisions: [ADR-0005](DECISIONS/0005-unified-agent-architecture.md)

## 1. Execution Pipeline (`backend/agent/`)

Every request to `/api/agent/run` or `/api/agent/stream` runs through a single bounded, server-controlled state machine:

```
Request (JWT) → ExecutionContext (server user_id/role/tz/gates)
  → Hard Policy Gate (policies.py: injection / cross-tenant / prohibited actions)
  → Conversation Context (memory.py: active FY, bounded turns, origin tags)
  → Intent Router & Date/FY Resolver (router.py: 16 intents, clarification gate)
  → Execution Mode:
       ├─ FAST_PATH        (zero LLM call; single deterministic tool)
       ├─ STANDARD         (bounded ModelProvider loop + tool registry)
       └─ COMPLEX_WORKFLOW (subtask decomposition + safe parallel reads)
  → Deterministic Verifier (verifier.py: citations, currency grounding, conflicts, rule status)
  → Typed AgentResponseContract + SSE Stream (streaming.py)
  → Conversation Persistence (origin-tagged: user_statement vs model_explanation)
```

## 2. Fail-Closed Safety Gates

- `AGENT_V2_PRIVATE_DATA_ENABLED=false` (default): blocks private DB/document/SQL tool calls until live PostgreSQL/Redis/`finmind_agent_ro` integration passes. Public tax KB tools and deterministic tax calculations remain usable.
- `DOCUMENT_EXTERNAL_LLM_ENABLED=false` (default): raw private documents are never sent to Groq or any external model provider.
- `DOCS_REAL_UPLOADS_ENABLED=false` & `DE_EXECUTION_ENABLED=false`: preserved unchanged.

## 3. SSE Streaming Protocol (`streaming.py`)

Monotonic sequence-numbered events (`id: <seq>`): `run_started`, `tool_started`, `tool_completed`, `tool_failed`, `clarification_required`, `evidence_available`, `response_delta`, `response_completed`, `run_cancelled`, `run_failed`. Verification executes strictly **before** emitting `response_completed`.
