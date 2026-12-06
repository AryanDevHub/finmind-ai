import clsx from "clsx";
import { motion } from "framer-motion";
import { Inbox, Search, X } from "lucide-react";
import { useMemo, useState } from "react";

import { spring, staggerRowContainer } from "@/lib/motion";
import type { Category, Transaction } from "@/types";
import { TransactionRow } from "./TransactionRow";
import { Skeleton } from "./ui/Skeleton";

type Filter = "all" | "flagged" | "expense" | "income";
const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "flagged", label: "Flagged" },
  { id: "expense", label: "Expenses" },
  { id: "income", label: "Income" },
];
const PAGE = 15;

interface Props {
  transactions: readonly Transaction[];
  loading?: boolean;
  onDelete: (id: string) => void;
  onInspect?: (tx: Transaction) => void;
  /** Dashboard preview mode: no filters, no search, fixed row count. */
  preview?: number;
  categoryFilter?: Category | null;
  merchantFilter?: string | null;
  onClearExternalFilters?: () => void;
}

/** Filterable, searchable financial transaction ledger with 25ms staggered rows. */
export function TransactionLedger({
  transactions,
  loading,
  onDelete,
  onInspect,
  preview,
  categoryFilter = null,
  merchantFilter = null,
  onClearExternalFilters,
}: Props) {
  const [filter, setFilter] = useState<Filter>("all");
  const [q, setQ] = useState("");
  const [visible, setVisible] = useState(PAGE);

  const preFiltered = useMemo(() => {
    return transactions.filter((t) => {
      if (categoryFilter && t.category !== categoryFilter) return false;
      if (merchantFilter && (t.merchant ?? "").trim().toLowerCase() !== merchantFilter.trim().toLowerCase()) return false;
      return true;
    });
  }, [transactions, categoryFilter, merchantFilter]);

  const counts = useMemo(
    () => ({
      all: preFiltered.length,
      flagged: preFiltered.filter((t) => t.is_flagged).length,
      expense: preFiltered.filter((t) => t.transaction_type === "expense").length,
      income: preFiltered.filter((t) => t.transaction_type === "income").length,
    }),
    [preFiltered]
  );

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return preFiltered.filter((t) => {
      if (filter === "flagged" && !t.is_flagged) return false;
      if ((filter === "expense" || filter === "income") && t.transaction_type !== filter) return false;
      return !needle || `${t.description} ${t.merchant ?? ""} ${t.category}`.toLowerCase().includes(needle);
    });
  }, [preFiltered, filter, q]);

  const shown = preview ? rows.slice(0, preview) : rows.slice(0, visible);
  const hasExternalFilter = Boolean(categoryFilter || merchantFilter);

  return (
    <div>
      {hasExternalFilter && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-md border border-emerald/25 bg-emerald/5 px-3 py-2 text-xs">
          <div className="flex flex-wrap items-center gap-2 text-ink-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-emerald">Active Drill-Down:</span>
            {categoryFilter && (
              <span className="rounded border border-border bg-void px-2 py-0.5 text-ink-1">Category: {categoryFilter}</span>
            )}
            {merchantFilter && (
              <span className="rounded border border-border bg-void px-2 py-0.5 text-ink-1">Merchant: {merchantFilter}</span>
            )}
          </div>
          {onClearExternalFilters && (
            <button
              type="button"
              onClick={onClearExternalFilters}
              className="inline-flex items-center gap-1 text-[11px] font-semibold text-ink-2 hover:text-ink-1"
            >
              <X className="h-3 w-3" /> Clear filters
            </button>
          )}
        </div>
      )}
      {!preview && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          {/* Segmented Filter Pills with shared layoutId */}
          <div role="tablist" aria-label="Filter transactions" className="flex gap-1 rounded-md border border-border bg-card p-1">
            {FILTERS.map((f) => {
              const active = filter === f.id;
              return (
                <button
                  key={f.id}
                  role="tab"
                  aria-selected={active}
                  onClick={() => {
                    setFilter(f.id);
                    setVisible(PAGE);
                  }}
                  className={clsx(
                    "relative flex items-center gap-1.5 rounded px-3 py-1 text-xs font-medium transition-colors duration-150",
                    active ? "text-ink-1" : "text-ink-3 hover:text-ink-1"
                  )}
                >
                  {active && (
                    <motion.span
                      layoutId="tx-filter-indicator"
                      transition={spring}
                      className="absolute inset-0 rounded border border-border-strong bg-surface"
                    />
                  )}
                  <span className="relative z-10">{f.label}</span>
                  <span
                    className={clsx(
                      "num relative z-10 rounded px-1 py-0.2 text-[10px]",
                      active ? "bg-void text-ink-1" : "text-ink-4"
                    )}
                  >
                    {counts[f.id]}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Quick Search */}
          <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-4" />
            <input
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setVisible(PAGE);
              }}
              placeholder="Filter by merchant, category..."
              aria-label="Search transactions"
              className="field !py-1.5 pl-8 pr-7 text-xs"
            />
            {q && (
              <button
                onClick={() => setQ("")}
                aria-label="Clear search"
                className="absolute right-2 top-1/2 -translate-y-1/2 text-ink-4 hover:text-ink-2"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>
      )}

      {loading ? (
        <div className="space-y-1.5">
          {Array.from({ length: preview ?? 5 }).map((_, i) => (
            <Skeleton key={i} className="h-[54px] rounded-md" />
          ))}
        </div>
      ) : shown.length === 0 ? (
        <div className="glass-static grid place-items-center gap-2 py-12 text-center">
          <Inbox className="h-6 w-6 text-ink-4" />
          <p className="text-xs font-semibold text-ink-2">
            {transactions.length ? "No transactions match your filter" : "No transactions recorded"}
          </p>
          <p className="text-[11px] text-ink-4">
            {transactions.length ? "Try clearing search keywords or switching filters." : "Connect a bank account or add an entry above."}
          </p>
        </div>
      ) : (
        <motion.ul
          key={`${filter}-${preview ?? visible}`}
          variants={staggerRowContainer}
          initial="hidden"
          animate="show"
          className="overflow-hidden rounded-lg border border-border bg-card"
        >
          {shown.map((t) => (
            <TransactionRow key={t.id} tx={t} onDelete={onDelete} onInspect={onInspect} />
          ))}
        </motion.ul>
      )}

      {!preview && rows.length > visible && (
        <button
          className="btn-secondary mx-auto mt-3 flex"
          onClick={() => setVisible((v) => v + PAGE)}
        >
          Show more ({rows.length - visible} remaining)
        </button>
      )}
    </div>
  );
}
