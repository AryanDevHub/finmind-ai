import clsx from "clsx";
import { ArrowRight, PiggyBank, Sparkles, Store } from "lucide-react";

import type { Route } from "@/hooks/useHashRoute";
import { utilizationColor } from "@/lib/budget";
import { formatINR } from "@/lib/format";
import { item } from "@/lib/motion";
import type { MerchantSummary } from "@/lib/metrics";
import type { Budget } from "@/types";
import { GlassCard } from "./ui/GlassCard";

interface Props {
  insights: readonly string[];
  merchants: readonly MerchantSummary[];
  budgets: readonly Budget[];
  selectedMerchant: string | null;
  onSelectMerchant: (merchant: string) => void;
  goTo: (r: Route) => void;
}

/** Smart Financial Insights, Top Merchants (clickable drill-down), and Budget Utilization summary. */
export function FinancialInsightsCard({
  insights,
  merchants,
  budgets,
  selectedMerchant,
  onSelectMerchant,
  goTo,
}: Props) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {/* Your Financial Insights */}
      <GlassCard variants={item} className="p-5">
        <h3 className="label mb-3 flex items-center gap-2">
          <Sparkles className="h-3.5 w-3.5 text-emerald" />
          <span>Your Financial Insights</span>
        </h3>
        {insights.length === 0 ? (
          <p className="py-8 text-center text-xs text-ink-3">Add transactions in this period to generate insights.</p>
        ) : (
          <ul className="space-y-2.5 text-xs leading-relaxed text-ink-2">
            {insights.map((text, idx) => (
              <li key={idx} className="flex items-start gap-2 rounded-md border border-border/70 bg-void px-3 py-2">
                <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald" />
                <span>{text}</span>
              </li>
            ))}
          </ul>
        )}
      </GlassCard>

      {/* Top Merchants */}
      <GlassCard variants={item} className="p-5">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="label flex items-center gap-2">
            <Store className="h-3.5 w-3.5 text-ink-3" />
            <span>Top Merchants</span>
          </h3>
          <span className="text-[11px] text-ink-4">Click to filter</span>
        </div>
        {merchants.length === 0 ? (
          <p className="py-8 text-center text-xs text-ink-3">No merchant expenses in this period.</p>
        ) : (
          <ul className="space-y-1.5">
            {merchants.map((m) => {
              const active = selectedMerchant === m.merchant;
              return (
                <li key={m.merchant}>
                  <button
                    type="button"
                    onClick={() => onSelectMerchant(m.merchant)}
                    aria-pressed={active}
                    className={clsx(
                      "flex w-full items-center justify-between gap-3 rounded-md px-3 py-2 text-left text-xs transition-colors",
                      active
                        ? "border border-emerald/40 bg-emerald/10 text-ink-1"
                        : "border border-border/60 bg-void hover:bg-surface/80 text-ink-2"
                    )}
                  >
                    <span className="min-w-0 truncate font-medium text-ink-1">
                      {m.merchant}
                      <span className="ml-2 text-[11px] text-ink-4">{m.count} tx</span>
                    </span>
                    <span className="num shrink-0 font-semibold text-ink-1">{formatINR(m.totalAmount)}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </GlassCard>

      {/* Budget Utilization */}
      <GlassCard variants={item} className="p-5">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="label flex items-center gap-2">
            <PiggyBank className="h-3.5 w-3.5 text-ink-3" />
            <span>Budget Utilization · Current Month</span>
          </h3>
          <button
            type="button"
            onClick={() => goTo("budgets")}
            className="inline-flex items-center gap-1 text-[11px] font-semibold text-brand hover:text-brand-hover"
          >
            <span>Manage</span>
            <ArrowRight className="h-3 w-3" />
          </button>
        </div>
        {budgets.filter((b) => typeof b.limit_amount === "number" && typeof b.percent_used === "number").length === 0 ? (
          <p className="py-8 text-center text-xs text-ink-3">No monthly budgets configured yet.</p>
        ) : (
          <ul className="space-y-3">
            {budgets
              .filter((b) => typeof b.limit_amount === "number" && typeof b.percent_used === "number")
              .slice(0, 5)
              .map((b) => {
                const pctUsed = Number.isFinite(b.percent_used) ? b.percent_used : 0;
                const pct = Math.min(100, Math.max(0, pctUsed));
                const color = utilizationColor(pctUsed);
                const remaining = b.limit_amount - b.spent_amount;
                return (
                  <li key={`${b.category}-${b.month}`} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-ink-1">{b.category}</span>
                      <span className="num text-[11px] text-ink-3">
                        {formatINR(b.spent_amount)} / {formatINR(b.limit_amount)}
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full border border-border/60 bg-void">
                      <div
                        className="h-full rounded-full transition-[width] duration-300 ease-[var(--ease-out)]"
                        style={{ width: `${pct}%`, backgroundColor: color }}
                      />
                    </div>
                    <div className="flex items-center justify-between text-[10px] text-ink-4">
                      <span className="num">{pctUsed.toFixed(0)}% used</span>
                      <span className={clsx("num", remaining < 0 ? "font-semibold text-danger" : "text-ink-3")}>
                        {remaining >= 0 ? `${formatINR(remaining)} left` : `${formatINR(Math.abs(remaining))} over`}
                      </span>
                    </div>
                  </li>
                );
              })}
          </ul>
        )}
      </GlassCard>
    </div>
  );
}
