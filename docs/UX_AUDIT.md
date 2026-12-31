# FinMind AI — UX & Frontend Audit Register (Phase 8)

> Last updated: **2026-12-31** · Skills reviewed: `frontend-design`, `animation-performance`.

| ID | Area | Severity | Finding | Phase 8 Status |
|---|---|---|---|---|
| **UX-01** | Bundle / Perf | High | Single `1,064.35 kB` (`298.58 kB` gzip) entry chunk eagerly loaded all routes & admin Data Ops | **Fixed:** `React.lazy` + `manualChunks` (`index-*.js = 156.00 kB / 46.09 kB gzip`) |
| **UX-02** | RBAC / Nav | High | `Data Ops` tab visible to non-admin users and Guest mode | **Fixed:** Hidden when `!isAdmin`; `#/data-engineering` deep-link renders honest `Administrator Access Required` panel |
| **UX-03** | Mobile Nav | Medium | Cramped `grid-cols-7` bottom bar on `360px` screens | **Fixed:** Horizontally scrollable `flex` bar with `min-h-[44px] min-w-[54px]` touch targets |
| **UX-04** | Accessibility | Medium | Missing skip link, `id="main-content"`, route-aware `document.title`, and `role="status"` fallback | **Fixed** & tested in `phase8ShellA11y.test.tsx` |
| **UX-05** | Packaging | Medium | `Dockerfile.data-engineering` lacked Celery/Redis worker deps and `COPY backend/` | **Fixed** (`requirements-worker.txt` + `Dockerfile.data-engineering`; Docker build `BLOCKED` offline) |
| **UX-06** | Bundle | Low | `BankConnectCard.tsx` statically imported by `Dashboard.tsx` caused Vite reporter note | **Fixed:** Static import in `App.tsx` removes reporter note cleanly |
| **UX-07** | Browser QA | Medium | Live browser verification against Guest Demo Mode (`http://127.0.0.1:4173`) | **Verified (Guest Mode):** 0 JS/page errors, 0 horizontal overflow at `1440px` & `390px`, light/dark toggle OK, `Data Ops` hidden & deep-link guarded, `#/intelligence` isolation verified (`final_step_36.png`); Lighthouse/axe-core remain pending |
| **UX-08** | Drawer UX | Low | `InspectionDrawer` stayed open across route transitions | **Fixed:** Closes automatically on `route` change in `App.tsx` |
| **UX-09** | TreeSHAP UX | Low | Long TreeSHAP labels crowded/truncated inside `420px` drawer | **Fixed:** Stacked 2-row layout in `ShapBars.tsx` |
| **UX-10** | Contrast | Low | Faint green sparkline on dark-mode `Monthly Inflow` KPI card | Open (minor visual polish) |
