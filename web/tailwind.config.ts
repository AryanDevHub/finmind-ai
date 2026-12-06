import type { Config } from "tailwindcss";

// FinMind AI Design System — Precision Swiss Fintech (Linear / Ramp / Stripe inspired)
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        void: "#09090B",        // Deep obsidian canvas
        card: "#0C0C0E",        // Elevated card surface
        surface: "#121215",     // Subtle hover / secondary surface
        elevated: "#141418",    // Modals, popovers, drawers
        border: {
          subtle: "#18181B",
          DEFAULT: "#1F1F23",   // Crisp 1px hairline border
          strong: "#2E2E34",    // Active / focus hairline
        },
        ink: {
          1: "#FAFAFA",         // Primary text
          2: "#A1A1AA",         // Secondary text
          3: "#71717A",         // Muted metadata
          4: "#52525B",         // Dim timestamps / icons
        },
        brand: {
          DEFAULT: "#FAFAFA",   // Swiss high-contrast neutral primary
          hover: "#E4E4E7",
          subtle: "rgba(250, 250, 250, 0.06)",
        },
        emerald: {
          DEFAULT: "#10B981",   // Cleared / healthy / positive
          hover: "#059669",
          subtle: "rgba(16, 185, 129, 0.08)",
        },
        gain: "#10B981",        // Income / savings / cleared
        warn: "#F59E0B",        // Velocity warnings / medium risk
        danger: "#EF4444",      // Blocked / fraud alerts
        signal: "#10B981",      // Semantic telemetry accent
      },
      fontFamily: {
        sans: ['"Inter Variable"', "Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ['"JetBrains Mono Variable"', "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        card: "none",
        cardHover: "none",
        modal: "0 16px 40px -12px rgba(0, 0, 0, 0.65)",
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
