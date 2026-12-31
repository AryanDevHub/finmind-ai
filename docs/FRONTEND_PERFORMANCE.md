# FinMind AI — Frontend Performance & Code-Splitting Report (Phase 8 & Phase 9)

> Measured build environment: Vite `5.4.21`, TypeScript `5.9.3`, Node `v22.14.0` (`npm --prefix web run build`, exit `0`, built in `16.15s`, **0 warnings, 0 reporter notes**).
> **Honesty notice:** Playwright/Chromium/Lighthouse are **not installed locally**, so **LCP, CLS, INP, and Lighthouse scores are NOT measured or claimed**. Only verified Vite build-level chunk metrics are reported below.

## 1. Before vs After Bundle Measurements

| Artifact / Chunk | Phase 6 Baseline | Phase 8 Enhanced Code-Split | Note |
|---|---|---|---|
| **Entry chunk (`index-*.js`)** | **`1,064.35 kB` (`298.58 kB` gzip)** | **`156.24 kB` (`46.10 kB` gzip)** | Entry chunk split; **NOT** an 85.3% full-page-load reduction (see §2) |
| **Chunk-size warning (`>500 kB`)** | Triggered (`>900 kB` limit) | **None (0 warnings)** | Clean split |
| **Vite static/dynamic reporter notes** | `BankConnectCard` overlap note | **0 reporter notes** | Resolved in Phase 8 enhanced pass |
| `vendor-charts` (`recharts`) | Inside main chunk | **`434.46 kB` (`115.18 kB` gzip)** | Loaded on routes using Recharts (incl. Overview) |
| `vendor-react` | Inside main chunk | `141.93 kB` (`45.47 kB` gzip) | Separately cacheable |
| `vendor-motion` (`framer-motion`) | Inside main chunk | `114.72 kB` (`37.89 kB` gzip) | Separately cacheable |
| `vendor-query` (`@tanstack/react-query`) | Inside main chunk | `40.71 kB` (`12.07 kB` gzip) | Separately cacheable |
| `vendor-icons` (`lucide-react`) | Inside main chunk | `33.49 kB` (`6.71 kB` gzip) | Separately cacheable |
| **`AIIntelligenceView` (lazy, `#/intelligence`)** | New in Phase 8 enhanced | `10.72 kB` (`3.81 kB` gzip) | Deferred until visited |
| **`TaxCaView` (lazy)** | Inside main chunk | `51.81 kB` (`13.42 kB` gzip) | Deferred until visited |
| **`DataEngineeringDashboard` (lazy, admin-only)** | Inside main chunk | `21.48 kB` (`5.39 kB` gzip) | Never fetched by ordinary users |
| **`AIChatDrawer` (lazy)** | Inside main chunk | `19.43 kB` (`6.63 kB` gzip) | Deferred until opened |
| **`InsightsView` (lazy)** | Inside main chunk | `17.20 kB` (`5.35 kB` gzip) | Deferred until visited |
| **`InspectionDrawer` (lazy)** | Inside main chunk | `9.36 kB` (`3.31 kB` gzip) | Deferred until opened |
| **`UpiPayModal` (lazy)** | Inside main chunk | `9.13 kB` (`3.45 kB` gzip) | Deferred until opened |
| **`AddTransactionPanel` (lazy)** | Inside main chunk | `8.70 kB` (`3.21 kB` gzip) | Deferred until opened |
| **`BudgetView` (lazy)** | Inside main chunk | `5.59 kB` (`2.18 kB` gzip) | Deferred until visited |
| **`CommandPalette` (lazy)** | Inside main chunk | `4.38 kB` (`1.93 kB` gzip) | Deferred until `⌘K` |
| **CSS (`index-*.css`)** | `64.37 kB` (`12.73 kB` gzip) | `65.77 kB` (`13.01 kB` gzip) | Minimal delta (`+0.28 kB` gzip) |

## 2. Honest Initial-Load Accounting

- **Do NOT claim an 85.3% full page-load reduction.** Only the *entry script* dropped `1,064.35 → 156.24 kB` (`298.58 → 46.10 kB` gzip).
- The **Overview (`Dashboard`)** route eagerly downloads `vendor-charts` (`434.46 kB` / `115.18 kB` gzip) plus core vendors (`vendor-react`, `vendor-motion`, `vendor-query`, `vendor-icons`) alongside `index-C96yzWI1.js` — totaling `~922 kB` raw (`~263 kB` gzip) across cacheable chunks before lazy routes (`TaxCaView`, `AIIntelligenceView`, `DataEngineeringDashboard`, etc.).
- Real engineering win: **better HTTP caching** (framework/chart vendors don't invalidate on app code edits), **route-deferred feature modules** (`TaxCaView`, `InsightsView`, `AIIntelligenceView`, admin-only `DataEngineeringDashboard`), and **zero >500 kB chunk warnings**.
- **Test coverage:** `npm --prefix web test -- --run` passed **`8/8` files, `66/66` tests** (Phase 8 enhanced).
