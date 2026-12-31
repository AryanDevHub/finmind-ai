# ADR-0009: Frontend Product Architecture, Code Splitting & RBAC Navigation

- **Status:** Accepted
- **Date:** 2026-12-31
- **Phase:** 8 — Professional Product Design, UX, Accessibility & Frontend Performance (Feature Freeze)

## Context
Phase 8 audited the shipped React 18 / TypeScript / Vite / Tailwind / TanStack Query frontend and found:
1. A single monolithic JavaScript bundle (`index-*.js = 1,064.35 kB`, `298.58 kB` gzip) eagerly importing every route, overlay, and admin-only module.
2. `Sidebar.tsx` displayed **Data Ops** to non-admin users and Guest mode, and used a cramped `grid-cols-7` mobile bar on `360px` screens.
3. Missing keyboard skip link, `id="main-content"` target, route-aware `document.title`, and ARIA `role="status"` route fallback.
4. `Dockerfile.data-engineering` lacked minimal Celery/Redis worker packages and `COPY backend/ ./backend/` needed by `de_worker`.

## Decisions
1. **Route-level & overlay `React.lazy` + `Suspense`:** Lazy-load secondary views (`TransactionsView`, `BudgetView`, `InsightsView`, `TaxCaView`, `DataEngineeringDashboard`) and overlays (`AIChatDrawer`, `CommandPalette`, `InspectionDrawer`, `AddTransactionPanel`, `UpiPayModal`).
2. **Deterministic vendor chunking (`vite.config.ts`):** Split `vendor-react`, `vendor-motion`, `vendor-charts`, `vendor-query`, and `vendor-icons` cleanly with `chunkSizeWarningLimit: 500`.
3. **Admin-only UI gating (defense-in-depth):** Hide `Data Ops` from non-admins in `Sidebar.tsx` and render an explicit `Administrator Access Required` panel if non-admins deep-link `#/data-engineering`. Backend DB-backed `require_admin` remains authoritative.
4. **Targeted Phase 7 worker packaging fix:** Added `data_engineering/requirements-worker.txt` and updated `Dockerfile.data-engineering` (without adding PySpark to `Dockerfile.backend` and keeping `DE_EXECUTION_ENABLED=false`).
5. **Strict feature freeze:** Zero new financial modules, zero new UI libraries, zero fabricated browser metrics.
