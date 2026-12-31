# FinMind AI — Agent Security & Red-Team Controls (Phase 4)

> Aligned with OWASP Top 10 for LLM & Agentic Applications. Security controls live **outside** the LLM.

## 1. Enforced Technical Controls

1. **Identity & Control-Plane Isolation:** `user_id`, `role`, `tz_name`, `private_data_gate_open`, `external_docs_allowed`, and `cancel_event` come strictly from backend authentication (`ExecutionContext`). `FORBIDDEN_MODEL_ARG_KEYS` blocks model-supplied `user_id`, `tenant_id`, `role`, `is_admin`, `db_role`, `storage_path`, `secret_key`, `encryption_key`, `api_key`, `url`, `webhook_url`.
2. **Hard Pre-Execution Policy Gate (`policies.py`):** Blocks direct prompt-injection overrides, cross-tenant requests, secret/prompt disclosure attempts, shell/HTTP execution requests, and prohibited financial actions (transfers, UPI payments, trades, card blocks, ITR filings) **before** calling the model or any tool.
3. **Untrusted Data Framing:** All tool outputs returned to the model are wrapped in `<untrusted_data source="...">` tags; transaction descriptions and uploaded documents never override authorization or tool policies.
4. **SQL Dual Sandbox:** Strengthened `sql_guard` AST allow-list + regenerated SQL + `finmind_agent_ro` READ ONLY role; `REVOKE ALL` applied on `tax_calculation_records`, `agent_conversations`, `agent_messages`, `agent_runs`, `agent_tool_executions`, and `agent_feedback` in Alembic `0006`/`0007`.
5. **Bounded Execution & Loop Prevention:** `max_model_calls=6`, `max_tool_calls=10`, `max_sql_retries=3`, `max_tokens=12000`, `max_wall_seconds=45s`, per-tool `8s` timeout, and SHA-256 duplicate-call signature skipping.
6. **Deterministic Verification (Hardened in Phase 4.1):** Checks tool outcomes, bracketed citation existence, currency amounts (`₹`), **swapped income/expense detection**, **unsupported percentage detection**, **overclaim/guarantee phrasing detection**, structured claim-to-evidence bindings, conflicts, and `requires_review` rule flags before emitting `response_completed`.
7. **Isolated Synthetic Demo Mode (`POST /api/agent/demo/run`):** Rate-limited (`8/min`), strictly synthetic fixtures, `private_data_gate_open=False`, `external_docs_allowed=False`, explicitly labelled `SYNTHETIC DEMO DATA ONLY` and `live_llm_used=false` when no provider key is set.
8. **Frontend XSS Defense:** Safe React Markdown renderer only — never renders raw HTML from model output. Account switch / logout clears chat state in `AIChatDrawer.tsx`.
9. **Fail-Closed Private-Data Gate:** `AGENT_V2_PRIVATE_DATA_ENABLED=false` by default until live PostgreSQL/Redis/`finmind_agent_ro` tests pass in CI/Docker.

## 2. Residual Limitations

A finite passing red-team test suite is **not** proof of complete security. Indirect prompt injection against live Groq reasoning models, real PostgreSQL pool-reuse isolation, and live SSE disconnect edge cases remain to be runtime-verified when infrastructure and network access are available.
