import clsx from "clsx";
import { motion } from "framer-motion";
import {
  Building2,
  Database,
  LayoutDashboard,
  LineChart,
  PanelLeftClose,
  PanelLeftOpen,
  PiggyBank,
  Receipt,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";

import type { Route } from "@/hooks/useHashRoute";
import { spring } from "@/lib/motion";
import { Logo } from "./Logo";

export const NAV: { id: Route; label: string; icon: LucideIcon }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "bank", label: "Bank Connect", icon: Building2 },
  { id: "transactions", label: "Transactions", icon: Receipt },
  { id: "budgets", label: "Budgets", icon: PiggyBank },
  { id: "insights", label: "Analytics", icon: LineChart },
  { id: "data-engineering", label: "Data Engineering", icon: Database },
];

interface Props {
  route: Route;
  onNavigate: (r: Route) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

/** Desktop: collapsible 240px/64px left rail. Mobile: bottom tab bar with 5 items. */
export function Sidebar({ route, onNavigate, collapsed, onToggleCollapse }: Props) {
  return (
    <>
      {/* Desktop Rail */}
      <nav
        aria-label="Primary"
        className={clsx(
          "sticky top-0 hidden h-screen shrink-0 flex-col border-r border-border bg-void transition-[width] duration-200 md:flex",
          collapsed ? "w-[64px] p-2.5" : "w-[240px] p-4"
        )}
      >
        <div className={clsx("mb-6 mt-1 flex items-center", collapsed ? "justify-center" : "justify-between px-1")}>
          {!collapsed && <Logo />}
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand navigation" : "Collapse navigation"}
            className="rounded-md border border-transparent p-1.5 text-ink-3 transition-colors hover:border-border hover:bg-surface hover:text-ink-1"
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          </button>
        </div>

        {!collapsed && (
          <div className="mb-5 px-1">
            <span className="inline-flex items-center gap-1.5 rounded border border-emerald/20 bg-emerald/5 px-2 py-0.5 text-[10px] font-semibold tracking-wide text-emerald">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald" />
              Verified Bank Sync
            </span>
          </div>
        )}

        <div className="space-y-1">
          {!collapsed && <p className="px-2 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-3">Platform</p>}
          <ul className="space-y-1">
            {NAV.map(({ id, label, icon: Icon }) => {
              const active = route === id;
              return (
                <li key={id}>
                  <button
                    onClick={() => onNavigate(id)}
                    aria-current={active ? "page" : undefined}
                    title={collapsed ? label : undefined}
                    className={clsx(
                      "group relative flex w-full items-center rounded-md py-2 text-xs font-medium tracking-wide transition-colors duration-150",
                      collapsed ? "justify-center px-0" : "gap-3 px-3",
                      active
                        ? "border border-border bg-surface text-ink-1"
                        : "border border-transparent text-ink-2 hover:bg-surface/60 hover:text-ink-1"
                    )}
                  >
                    {active && (
                      <motion.span
                        layoutId="nav-active-indicator"
                        transition={spring}
                        className="absolute -left-px top-1.5 bottom-1.5 w-[2px] rounded-full bg-emerald"
                      />
                    )}
                    <Icon className={clsx("h-4 w-4 shrink-0 transition-colors", active ? "text-emerald" : "text-ink-3 group-hover:text-ink-2")} />
                    {!collapsed && <span className="truncate">{label}</span>}
                  </button>
                </li>
              );
            })}
          </ul>
        </div>

        {/* Security & System Info Footer */}
        <div className={clsx("mt-auto border-t border-border pt-4", collapsed ? "flex justify-center" : "px-2")}>
          <div className="flex items-center gap-2 text-[11px] font-medium text-ink-3" title="256-Bit Encrypted">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-emerald" />
            {!collapsed && <span>256-Bit Encrypted</span>}
          </div>
          {!collapsed && (
            <p className="num mt-1.5 text-[10px] leading-relaxed text-ink-4">
              LightGBM ML · TreeSHAP<br />
              pgvector · SQL Guard
            </p>
          )}
        </div>
      </nav>

      {/* Mobile Bottom Navigation */}
      <nav aria-label="Primary Mobile" className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-6 border-t border-border bg-void/95 px-1 pb-[max(env(safe-area-inset-bottom),0.4rem)] pt-2 backdrop-blur-md md:hidden">
        {NAV.map(({ id, label, icon: Icon }) => {
          const active = route === id;
          return (
            <button
              key={id}
              onClick={() => onNavigate(id)}
              aria-current={active ? "page" : undefined}
              className={clsx(
                "relative flex flex-col items-center gap-1 rounded-md py-1 text-[10px] font-semibold transition-colors",
                active ? "text-emerald" : "text-ink-3 hover:text-ink-2"
              )}
            >
              <Icon className="h-4 w-4" />
              <span className="truncate">{label.split(" ")[0]}</span>
            </button>
          );
        })}
      </nav>
    </>
  );
}
