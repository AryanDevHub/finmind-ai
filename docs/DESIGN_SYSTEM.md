# FinMind AI — Design System (Phase 8)

> Source of truth: [`web/src/index.css`](../web/src/index.css) · Dual-theme precision fintech aesthetic (clean light mode + slate-teal obsidian dark mode).

## 1. Color Tokens

| Role | Light (`html.light`) | Dark (`html.dark`) |
|---|---|---|
| Canvas (`--c-void`) | `#F3F5F4` | `#0B1115` |
| Card (`--c-card`) | `#FFFFFF` | `#131B21` |
| Surface (`--c-surface`) | `#F6F8F7` | `#19232B` |
| Border (`--c-border`) | `#E2E8E5` | `#212D36` |
| Primary ink (`--c-ink-1`) | `#0F172A` | `#F8FAFC` |
| Secondary ink (`--c-ink-2`) | `#475569` | `#CBD5E1` |
| Muted ink (`--c-ink-3`) | `#64748B` | `#94A3B8` |
| Brand accent (`--c-brand`) | `#0F291E` | `#34D399` |
| Semantic risk | Emerald `#10B981` / Amber `#F59E0B` / Crimson `#EF4444` | Same, paired with text labels & icons |

## 2. Typography & Numerals
- UI hierarchy: `Inter` / `Plus Jakarta Sans` (self-hosted `@fontsource-variable`).
- Financial figures, IDs, latencies, scores, SQL traces: `JetBrains Mono` with `.num` (`tabular-nums slashed-zero`).

## 3. Motion & Performance Rules
- Follows `.agents/skills/animation-performance/SKILL.md`: animate `transform`/`opacity` only, avoid `transition: all`, wrap root in `<MotionConfig reducedMotion="user">`, keep CSS `prefers-reduced-motion` clamp.
- Focus rings: global `*:focus-visible` `ring-2 ring-emerald/60 ring-offset-2 ring-offset-void`.
