# FinMind AI — Agent Tool Registry (Phase 6)

> Registry version: `4.1.0` (extended in Phases 5–6) · Source: [`backend/agent/tools/catalog.py`](../backend/agent/tools/catalog.py) · **44 typed read-only tools**

All tools enforce: Pydantic v2 `extra="forbid"` input validation, backend-injected `ExecutionContext` (`user_id` NEVER accepted from model args), `FORBIDDEN_MODEL_ARG_KEYS` rejection, per-tool timeout (`8.0s`), output size cap (`8,000` chars), duplicate-call loop prevention, and zero fabricated results when gated/unavailable.

| Domain | Registered Tools | Sensitivity |
|---|---|---|
| **Transactions** (9) | `query_transactions`, `get_transaction_details`, `search_transactions`, `aggregate_spending`, `compare_spending_periods`, `get_top_merchants`, `get_income_expense_summary`, `find_flagged_transactions`, `run_sql_query` (AST guard + `finmind_agent_ro`) | `private_financial` |
| **Documents** (4) | `list_financial_documents`, `search_document_evidence`, `get_extracted_financial_facts`, `get_document_reconciliation_findings` | `private_financial` |
| **Profile** (1) | `get_financial_profile` | `private_financial` |
| **Tax & Public KB** (9) | `get_supported_tax_periods`, `search_tax_knowledge`, `get_tax_rule_evidence`, `calculate_tax`, `compare_tax_regimes`, `evaluate_deduction_eligibility`, `identify_deduction_gaps`, `simulate_tax_scenario`, `generate_tax_audit_pack` | `public` / `internal` |
| **Risk** (6) | `get_transaction_risk`, `explain_transaction_risk`, `get_recent_fraud_alerts`, `get_spending_anomalies`, `get_risk_policy_summary`, `get_alert_feedback_status` | `private_financial` / `internal` |
| **Planning** (14) | `get_budget_status`, `get_spending_forecast`, `get_cashflow_summary`, `get_financial_position`, `get_emergency_reserve_status`, `calculate_loan_schedule`, `compare_loan_scenarios`, `simulate_financial_scenario`, `get_recurring_transactions`, `project_cashflow`, `get_financial_goals`, `calculate_goal_funding`, `get_proactive_financial_insights`, `explain_financial_insight` | `private_financial` / `internal` |
| **Reporting** (1) | `generate_financial_summary` | `private_financial` |
