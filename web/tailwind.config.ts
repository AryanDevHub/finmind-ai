import type { Config } from "tailwindcss";

// FinMind AI Design System — Mint-Forest Swiss Fintech (Fynix Light default + Obsidian Dark toggle)
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        void: "rgb(var(--c-void) / <alpha-value>)",
        card: "rgb(var(--c-card) / <alpha-value>)",
        surface: "rgb(var(--c-surface) / <alpha-value>)",
        elevated: "rgb(var(--c-elevated) / <alpha-value>)",
        border: {
          subtle: "rgb(var(--c-border-subtle) / <alpha-value>)",
          DEFAULT: "rgb(var(--c-border) / <alpha-value>)",
          strong: "rgb(var(--c-border-strong) / <alpha-value>)",
        },
        ink: {
          1: "rgb(var(--c-ink-1) / <alpha-value>)",
          2: "rgb(var(--c-ink-2) / <alpha-value>)",
          3: "rgb(var(--c-ink-3) / <alpha-value>)",
          4: "rgb(var(--c-ink-4) / <alpha-value>)",
        },
        brand: {
          DEFAULT: "rgb(var(--c-brand) / <alpha-value>)",
          hover: "rgb(var(--c-brand-hover) / <alpha-value>)",
          subtle: "rgb(var(--c-brand) / 0.08)",
        },
        forest: {
          DEFAULT: "#0F291E",
          hover: "#163B2B",
        },
        mint: {
          DEFAULT: "#9BE469",
          hover: "#89D954",
          soft: "#E9F9DD",
        },
        emerald: {
          DEFAULT: "#10B981",
          hover: "#059669",
          subtle: "rgba(16, 185, 129, 0.08)",
        },
        gain: "#10B981",
        warn: "#F59E0B",
        danger: "#EF4444",
        signal: "#10B981",
      },
      fontFamily: {
        sans: ['"Inter Variable"', "Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ['"JetBrains Mono Variable"', "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px 0 rgba(15, 41, 30, 0.03)",
        cardHover: "0 4px 12px -2px rgba(15, 41, 30, 0.06)",
        modal: "0 16px 40px -12px rgba(0, 0, 0, 0.25)",
      },
      keyframes: {
        shimmer: { "100%": { transform: "translateX(100%)" } },
      },
      animation: {
        shimmer: "shimmer 1.8s infinite",
      },
    },
  },
  plugins: [],
} satisfies Config;
