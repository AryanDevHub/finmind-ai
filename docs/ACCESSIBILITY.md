# FinMind AI — Accessibility Status (Phase 8 & Phase 9)

> Target standard: **WCAG 2.2 AA** · Last updated: **2026-12-31 (Phase 9)**

## 1. Verified in Code & Vitest (`jsdom` — `66/66` tests pass)
- **Skip link:** `<a href="#main-content" class="sr-only focus:not-sr-only ...">Skip to main content</a>` lands on `<main id="main-content" tabIndex={-1}>`.
- **Dynamic document titles:** `document.title` updates per route (`Overview — FinMind AI`, `AI Intelligence — FinMind AI`, etc.).
- **ARIA landmarks & live states:** `Sidebar` labels `Primary` / `Primary Mobile` / `Theme switcher`; `RouteFallback` exposes `role="status" aria-live="polite"`; `FraudGauge` exposes accessible meter; `InspectionDrawer` uses `role="dialog" aria-modal="true"` with Escape close.
- **Reduced motion:** `<MotionConfig reducedMotion="user">` + `@media (prefers-reduced-motion: reduce)` CSS fallback.
- **Color independence:** Risk tiers pair icons and explicit text labels (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`, `UNSCORED`) — never color alone.
- **Touch targets:** Mobile bottom nav buttons enforce `min-h-[44px] min-w-[54px]` with horizontal scrolling on narrow viewports.
- **RBAC nav hygiene:** `Data Ops` navigation item is hidden from non-admins and `#/data-engineering` deep-link is guarded.

## 2. Verified in Live Browser QA (Guest Demo Mode, `http://127.0.0.1:4173`)
- Visually inspected rendered dual-theme UI across Overview, AI Intelligence (`#/intelligence`), drawer states, and TreeSHAP bars via built-in browser subagent (host-verified screenshot: `final_step_36.png`).
- **Two real UX defects found and fixed in Phase 8:**
  1. `InspectionDrawer` remained open when switching routes → now closes automatically on `route` change in `web/src/App.tsx`.
  2. `ShapBars.tsx` truncated long feature labels → refactored to clean 2-row stacked layout.

## 3. Blocked / Not Yet Executed
- Automated **axe-core** DOM audit (`playwright` / `@axe-core/playwright`), formal **NVDA/VoiceOver** screen-reader walkthrough, and **Lighthouse Accessibility ≥ 95** score are **`BLOCKED`** locally because Playwright/Chromium/Lighthouse CLI are not installed in this environment.
