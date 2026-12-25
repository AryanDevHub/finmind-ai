import clsx from "clsx";
import { useMemo } from "react";

import { formatINR } from "@/lib/format";
import type { Transaction } from "@/types";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;
const MAX_BLOCKS = 6;

interface Props {
  transactions: readonly Transaction[];
}

/**
 * Fynix-style Segmented Block Cashflow Matrix across weekdays (Mon–Sun).
 * Visualizes income (deep forest / emerald) vs expense (mint / neutral) density per weekday.
 */
export function CashflowMatrix({ transactions }: Props) {
  const buckets = useMemo(() => {
    const map = DAYS.map((day) => ({ day, income: 0, expense: 0 }));
    for (const tx of transactions) {
      const jsDay = new Date(tx.occurred_at).getDay(); // 0=Sun..6=Sat
      const idx = jsDay === 0 ? 6 : jsDay - 1;
      const bucket = map[idx]!;
      if (tx.transaction_type === "income") bucket.income += tx.amount;
      else bucket.expense += tx.amount;
    }
    const maxVal = Math.max(1, ...map.map((b) => Math.max(b.income, b.expense)));
    return map.map((b) => ({
      ...b,
      activeBlocks: Math.max(
        b.income + b.expense > 0 ? 1 : 0,
        Math.round(((b.income + b.expense) / (maxVal * 1.4)) * MAX_BLOCKS)
      ),
      isIncomeDominant: b.income >= b.expense,
    }));
  }, [transactions]);

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-7 gap-2 pt-1">
        {buckets.map((b) => (
          <div
            key={b.day}
            title={`${b.day}: Income ${formatINR(b.income)} · Expense ${formatINR(b.expense)}`}
            className="flex flex-col items-center gap-1.5"
          >
            <div className="flex w-full flex-col-reverse gap-1">
              {Array.from({ length: MAX_BLOCKS }).map((_, level) => {
                const filled = level < b.activeBlocks;
                return (
                  <div
                    key={level}
                    className={clsx(
                      "h-3.5 w-full rounded-[4px] transition-colors duration-200",
                      !filled
                        ? "bg-surface"
                        : b.isIncomeDominant
                        ? level >= 4
                          ? "bg-forest dark:bg-emerald"
                          : "bg-forest/75 dark:bg-emerald/75"
                        : level >= 4
                        ? "bg-mint"
                        : "bg-mint/70 dark:bg-emerald/45"
                    )}
                  />
                );
              })}
            </div>
            <span className="num text-[11px] font-medium text-ink-3">{b.day}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
