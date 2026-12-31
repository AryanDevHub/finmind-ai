import clsx from "clsx";
import { motion } from "framer-motion";

import { spring } from "@/lib/motion";
import type { SHAPValue } from "@/types";

/**
 * Diverging attribution bars. Right/crimson pushes the fraud score UP, left/emerald pulls it DOWN.
 * Bar length is proportional to |contribution| relative to the largest driver shown.
 * Values are TreeSHAP contributions in LOG-ODDS (not percentage points); the server returns the top 3.
 */
export function ShapBars({ factors, compact = false }: { factors: readonly SHAPValue[]; compact?: boolean }) {
  if (!factors.length) return <p className="text-sm text-ink-3">No attribution recorded for this transaction.</p>;
  const max = Math.max(...factors.map((f) => Math.abs(f.contribution)), 1e-9);
  return (
    <div>
      <ul className="space-y-2.5" aria-label="Feature attributions">
        {factors.map((f, i) => {
          const up = f.contribution > 0;
          const pct = (Math.abs(f.contribution) / max) * 100;
          return (
            <li key={f.feature} className="space-y-1.5">
              <div className="flex items-baseline justify-between gap-2">
                <span className="min-w-0 text-[12.5px] leading-snug text-ink-2">
                  {f.label}
                  {!f.feature.startsWith("cat_") && (
                    <span className="num ml-1.5 text-[11px] text-ink-4">
                      ({Number.isInteger(f.value) ? f.value : f.value.toFixed(2)})
                    </span>
                  )}
                </span>
                {!compact && (
                  <span className={clsx("num shrink-0 text-right text-xs font-semibold", up ? "text-danger" : "text-gain")}>
                    {f.contribution > 0 ? "+" : ""}{f.contribution.toFixed(2)}
                  </span>
                )}
              </div>
              <div className="relative h-2" aria-hidden>
                <div className="absolute inset-0 rounded-full bg-surface" />
                <div className="absolute inset-y-0 left-1/2 w-px bg-border-strong" />
                <motion.div
                  className={clsx("absolute inset-y-0 rounded-full", up ? "left-1/2 origin-left bg-danger" : "right-1/2 origin-right bg-gain")}
                  style={{ width: `${pct / 2}%` }}
                  initial={{ scaleX: 0 }}
                  animate={{ scaleX: 1 }}
                  transition={{ ...spring, delay: 0.06 + i * 0.05 }}
                />
              </div>
            </li>
          );
        })}
      </ul>
      <p className="mt-3 text-[11px] leading-relaxed text-ink-4">
        ← lowers risk · raises risk →  Contributions are TreeSHAP values in log-odds; the model reports its top 3 drivers.
      </p>
    </div>
  );
}
