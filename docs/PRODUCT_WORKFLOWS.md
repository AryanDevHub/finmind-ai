# FinMind AI — Product Workflows & Navigation Map (Phase 8)

> Last updated: **2026-12-31** · Hash router (`useHashRoute.ts`) supports deep linking and browser back/forward.

| Route | Sidebar Label | Lazy Chunk | Access | Core Capabilities |
|---|---|---|---|---|
| `#/dashboard` | Overview | Entry (`Dashboard`) | Auth / Guest | KPI summary, spending visuals, bank sync card, flagged alerts, quick actions |
| `#/transactions` | Activity | `TransactionsView` | Auth / Guest | Search, filter, inspect (`InspectionDrawer` + TreeSHAP + `RiskFeedbackPanel`) |
| `#/budgets` | Budgets | `BudgetView` | Auth / Guest | Category limits, utilization bars, overrun indicators |
| `#/insights` | Analytics & Planning | `InsightsView` | Auth / Guest | Anomalies, forecast, `PlanningWorkspace` (position, loans, goals, scenarios, insights) |
| `#/ca` | Tax & Documents | `TaxCaView` | Auth / Guest | `DocumentsWorkspace` (`DOCS_REAL_UPLOADS_ENABLED=false`) + `BackendTaxWorkspace` (`FY 2026-27` gated) |
| `#/bank` | Bank Sync | Entry (shared w/ Dashboard) | Auth / Guest | Setu AA sandbox consent & sync (simulated) |
| `#/data-engineering` | Data Ops | `DataEngineeringDashboard` | **Admin only** | Hidden for non-admins; deep-link blocked with honest message; backend `require_admin` authoritative; `DE_EXECUTION_ENABLED=false` |
| Overlay (`A` / button) | AI Intelligence | `AIChatDrawer` | Auth / Guest | Unified SSE agent (44 tools), stop/cancel, citations, tables, feedback, conversation management |
