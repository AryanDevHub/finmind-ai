import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Building2, LayoutDashboard, LineChart, PiggyBank, Plus, Receipt, Search, Sparkles, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import type { Route } from "@/hooks/useHashRoute";
import { formatINR } from "@/lib/format";
import { spring } from "@/lib/motion";
import type { Transaction } from "@/types";

interface Props {
  open: boolean;
  onClose: () => void;
  onNavigate: (r: Route) => void;
  onAdd: () => void;
  onToggleChat: () => void;
  onInspectTx: (tx: Transaction) => void;
  transactions: readonly Transaction[];
}

interface CommandItem {
  id: string;
  group: "Navigation" | "Actions" | "Transactions";
  label: string;
  meta?: string;
  shortcut?: string;
  icon: typeof Search;
  run: () => void;
}

const NAV_COMMANDS: { id: Route; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "dashboard", label: "Go to Dashboard", icon: LayoutDashboard },
  { id: "bank", label: "Go to Bank Connect", icon: Building2 },
  { id: "transactions", label: "Go to Transactions", icon: Receipt },
  { id: "budgets", label: "Go to Budgets", icon: PiggyBank },
  { id: "insights", label: "Go to Analytics", icon: LineChart },
];

/** ⌘K Command Palette for instant navigation, actions, and transaction inspection. */
export function CommandPalette({ open, onClose, onNavigate, onAdd, onToggleChat, onInspectTx, transactions }: Props) {
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setActiveIndex(0);
    const timer = setTimeout(() => inputRef.current?.focus(), 40);
    return () => clearTimeout(timer);
  }, [open]);

  const items = useMemo<CommandItem[]>(() => {
    const q = query.trim().toLowerCase();
    const base: CommandItem[] = [
      ...NAV_COMMANDS.map((n) => ({
        id: `nav-${n.id}`,
        group: "Navigation" as const,
        label: n.label,
        icon: n.icon,
        run: () => { onNavigate(n.id); onClose(); },
      })),
      {
        id: "act-add",
        group: "Actions",
        label: "Add Transaction",
        shortcut: "N",
        icon: Plus,
        run: () => { onClose(); onAdd(); },
      },
      {
        id: "act-chat",
        group: "Actions",
        label: "Toggle AI Advisor",
        shortcut: "A",
        icon: Sparkles,
        run: () => { onClose(); onToggleChat(); },
      },
    ];

    const matchingTxs = transactions
      .filter((t) => !q || `${t.description} ${t.merchant ?? ""} ${t.category}`.toLowerCase().includes(q))
      .slice(0, q ? 6 : 3)
      .map<CommandItem>((t) => ({
        id: `tx-${t.id}`,
        group: "Transactions",
        label: t.description,
        meta: `${t.category} · ${formatINR(t.amount)}`,
        icon: Receipt,
        run: () => { onClose(); onInspectTx(t); },
      }));

    const filteredBase = q ? base.filter((b) => b.label.toLowerCase().includes(q)) : base;
    return [...filteredBase, ...matchingTxs];
  }, [query, transactions, onNavigate, onAdd, onToggleChat, onInspectTx, onClose]);

  useEffect(() => {
    setActiveIndex((idx) => Math.min(idx, Math.max(0, items.length - 1)));
  }, [items.length]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); return; }
      if (e.key === "ArrowDown") { e.preventDefault(); setActiveIndex((i) => (items.length ? (i + 1) % items.length : 0)); return; }
      if (e.key === "ArrowUp") { e.preventDefault(); setActiveIndex((i) => (items.length ? (i - 1 + items.length) % items.length : 0)); return; }
      if (e.key === "Enter" && items[activeIndex]) { e.preventDefault(); items[activeIndex].run(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, items, activeIndex, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-[14vh]">
          <motion.div
            className="absolute inset-0 bg-void/80 backdrop-blur-sm"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label="Command palette"
            initial={{ opacity: 0, y: -8, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.98 }}
            transition={spring}
            className="glass-elevated relative w-full max-w-lg overflow-hidden bg-card"
          >
            <div className="flex items-center gap-2.5 border-b border-border px-3.5 py-3">
              <Search className="h-4 w-4 shrink-0 text-ink-3" />
              <input
                ref={inputRef}
                value={query}
                onChange={(e) => { setQuery(e.target.value); setActiveIndex(0); }}
                placeholder="Jump to route, run action, or inspect transaction..."
                aria-label="Command search"
                className="flex-1 bg-transparent text-sm text-ink-1 placeholder:text-ink-4 focus:outline-none"
              />
              <button
                type="button"
                onClick={onClose}
                aria-label="Close command palette"
                className="rounded p-1 text-ink-3 hover:bg-surface hover:text-ink-1"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="max-h-[340px] overflow-y-auto p-1.5">
              {items.length === 0 ? (
                <p className="py-8 text-center text-xs text-ink-3">No matching commands or transactions.</p>
              ) : (
                <ul role="listbox" aria-label="Commands">
                  {items.map((item, idx) => {
                    const Icon = item.icon;
                    const active = idx === activeIndex;
                    return (
                      <li key={item.id}>
                        <button
                          type="button"
                          role="option"
                          aria-selected={active}
                          onMouseEnter={() => setActiveIndex(idx)}
                          onClick={item.run}
                          className={clsx(
                            "flex w-full items-center gap-3 rounded-md px-3 py-2 text-left text-xs transition-colors",
                            active ? "bg-surface text-ink-1" : "text-ink-2 hover:bg-surface/60"
                          )}
                        >
                          <Icon className={clsx("h-3.5 w-3.5 shrink-0", active ? "text-emerald" : "text-ink-3")} />
                          <span className="min-w-0 flex-1 truncate font-medium">{item.label}</span>
                          {item.meta && <span className="num text-[11px] text-ink-3">{item.meta}</span>}
                          {item.shortcut ? (
                            <kbd className="num rounded border border-border bg-void px-1.5 py-0.5 text-[10px] text-ink-3">
                              {item.shortcut}
                            </kbd>
                          ) : (
                            active && <ArrowRight className="h-3 w-3 text-ink-3" />
                          )}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            <div className="flex items-center justify-between border-t border-border bg-void/60 px-3.5 py-2 text-[10px] text-ink-4">
              <span>↑↓ Navigate · ↵ Execute · Esc Close</span>
              <span className="num">⌘K</span>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
