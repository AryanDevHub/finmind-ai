import clsx from "clsx";
import { motion } from "framer-motion";
import {
  Building2,
  Database,
  LayoutGrid,
  LineChart,
  Moon,
  PiggyBank,
  Receipt,
  Scale,
  Sparkles,
  Sun,
  type LucideIcon,
} from "lucide-react";

import type { Route } from "@/hooks/useHashRoute";
import { spring } from "@/lib/motion";
import { useTheme } from "@/lib/theme";

export const NAV: { id: Route; label: string; shortLabel: string; icon: LucideIcon; adminOnly?: boolean }[] = [
  { id: "dashboard", label: "Overview", shortLabel: "Overview", icon: LayoutGrid },
  { id: "transactions", label: "Activity", shortLabel: "Activity", icon: Receipt },
  { id: "intelligence", label: "AI Intelligence", shortLabel: "AI Intel", icon: Sparkles },
  { id: "budgets", label: "Budgets", shortLabel: "Budgets", icon: PiggyBank },
  { id: "insights", label: "Analytics & Planning", shortLabel: "Planning", icon: LineChart },
  { id: "ca", label: "Tax & Documents", shortLabel: "Tax/Docs", icon: Scale },
  { id: "bank", label: "Bank Sync", shortLabel: "Bank", icon: Building2 },
  { id: "data-engineering", label: "Data Ops", shortLabel: "Data Ops", icon: Database, adminOnly: true },
];

interface Props {
  route: Route;
  onNavigate: (r: Route) => void;
  isAdmin?: boolean;
  collapsed?: boolean;
  onToggleCollapse?: () => void;
}

/**
 * Floating Vertical Pill Rail:
 *  - Top pill: Light / Dark theme toggle with hover tooltips
 *  - Main pill: Vertical icon navigation with active mint circle & crisp hover tooltips
 *  - Admin-only routes (Data Ops) are hidden from non-admins (backend RBAC remains authoritative)
 *  - Mobile: Horizontally scrollable fixed bottom tab bar with 44px+ touch targets
 */
export function Sidebar({ route, onNavigate, isAdmin = false }: Props) {
  const { theme, setTheme } = useTheme();
  const visibleNav = NAV.filter((item) => !item.adminOnly || isAdmin);

  return (
    <>
      {/* Desktop Floating Pill Rail */}
      <aside
        aria-label="Primary"
        className="sticky top-[76px] z-30 hidden h-[calc(100vh-92px)] w-[68px] shrink-0 flex-col items-center gap-4 pt-2 md:flex"
      >
        {/* Theme Switcher Pill (Sun / Moon) */}
        <div
          role="group"
          aria-label="Theme switcher"
          className="flex flex-col items-center gap-1.5 rounded-full border border-border bg-card p-1.5 shadow-card"
        >
          <button
            type="button"
            onClick={() => setTheme("light")}
            aria-label="Light mode"
            aria-pressed={theme === "light"}
            className={clsx(
              "group relative flex h-9 w-9 items-center justify-center rounded-full transition-[background-color,color,transform] duration-[160ms] ease-[var(--ease-out)] active:scale-[0.97]",
              theme === "light" ? "bg-mint text-forest shadow-sm" : "text-ink-3 hover:bg-surface hover:text-ink-1"
            )}
          >
            <Sun className="h-4 w-4" />
            <span
              role="tooltip"
              className="pointer-events-none absolute left-full ml-3 origin-left scale-95 whitespace-nowrap rounded-lg border border-border bg-forest px-2.5 py-1 text-[11px] font-medium text-white opacity-0 shadow-card transition-[transform,opacity] duration-150 ease-[var(--ease-out)] -translate-x-1 group-hover:translate-x-0 group-hover:scale-100 group-hover:opacity-100 group-focus-visible:translate-x-0 group-focus-visible:scale-100 group-focus-visible:opacity-100 dark:bg-card dark:text-ink-1"
            >
              Light mode
            </span>
          </button>
          <button
            type="button"
            onClick={() => setTheme("dark")}
            aria-label="Dark mode"
            aria-pressed={theme === "dark"}
            className={clsx(
              "group relative flex h-9 w-9 items-center justify-center rounded-full transition-[background-color,color,transform] duration-[160ms] ease-[var(--ease-out)] active:scale-[0.97]",
              theme === "dark" ? "bg-mint text-forest shadow-sm" : "text-ink-3 hover:bg-surface hover:text-ink-1"
            )}
          >
            <Moon className="h-4 w-4" />
            <span
              role="tooltip"
              className="pointer-events-none absolute left-full ml-3 origin-left scale-95 whitespace-nowrap rounded-lg border border-border bg-forest px-2.5 py-1 text-[11px] font-medium text-white opacity-0 shadow-card transition-[transform,opacity] duration-150 ease-[var(--ease-out)] -translate-x-1 group-hover:translate-x-0 group-hover:scale-100 group-hover:opacity-100 group-focus-visible:translate-x-0 group-focus-visible:scale-100 group-focus-visible:opacity-100 dark:bg-card dark:text-ink-1"
            >
              Dark mode
            </span>
          </button>
        </div>

        {/* Vertical Navigation Pill */}
        <nav className="flex flex-col items-center gap-1.5 rounded-full border border-border bg-card p-1.5 shadow-card">
          {visibleNav.map(({ id, label, icon: Icon }) => {
            const active = route === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => onNavigate(id)}
                aria-current={active ? "page" : undefined}
                aria-label={label}
                className={clsx(
                  "group relative flex h-10 w-10 items-center justify-center rounded-full transition-[color,background-color,transform] duration-[160ms] ease-[var(--ease-out)] active:scale-[0.97]",
                  active ? "text-forest" : "text-ink-3 hover:bg-surface hover:text-ink-1"
                )}
              >
                {active && (
                  <motion.span
                    layoutId="side-nav-pill"
                    transition={spring}
                    className="absolute inset-0 rounded-full bg-mint"
                  />
                )}
                <Icon className="relative z-10 h-[18px] w-[18px]" />
                {/* Hover / Focus Name Tooltip */}
                <span
                  role="tooltip"
                  className="pointer-events-none absolute left-full z-50 ml-3 origin-left scale-95 whitespace-nowrap rounded-lg border border-border bg-forest px-2.5 py-1 text-[11px] font-semibold tracking-wide text-white opacity-0 shadow-cardHover transition-[transform,opacity] duration-150 ease-[var(--ease-out)] -translate-x-1 group-hover:translate-x-0 group-hover:scale-100 group-hover:opacity-100 group-focus-visible:translate-x-0 group-focus-visible:scale-100 group-focus-visible:opacity-100 dark:bg-card dark:text-ink-1"
                >
                  {label}
                </span>
              </button>
            );
          })}
        </nav>
      </aside>

      {/* Mobile Bottom Navigation */}
      <nav
        aria-label="Primary Mobile"
        className="fixed inset-x-0 bottom-0 z-30 flex items-center justify-around gap-1 overflow-x-auto border-t border-border bg-card/95 px-2 pb-[max(env(safe-area-inset-bottom),0.45rem)] pt-1.5 backdrop-blur-md md:hidden"
      >
        {visibleNav.map(({ id, shortLabel, icon: Icon }) => {
          const active = route === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => onNavigate(id)}
              aria-current={active ? "page" : undefined}
              className={clsx(
                "relative flex min-h-[44px] min-w-[54px] flex-1 flex-col items-center justify-center gap-1 rounded-lg px-1 py-1 text-[10px] font-semibold transition-colors",
                active ? "text-emerald" : "text-ink-3 hover:text-ink-1"
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className="truncate">{shortLabel}</span>
            </button>
          );
        })}
      </nav>
    </>
  );
}
