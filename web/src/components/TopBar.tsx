import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { Lock, LogOut, Moon, Plus, Search, Sparkles, Sun } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import type { Route } from "@/hooks/useHashRoute";
import type { Heartbeat } from "@/hooks/useHeartbeat";
import { popoverTransition } from "@/lib/motion";
import { THREAT_STYLE } from "@/lib/risk";
import { useTheme } from "@/lib/theme";
import type { ThreatLevel, User } from "@/types";
import { Logo } from "./Logo";
import { NAV } from "./Sidebar";

interface Props {
  route: Route;
  onNavigate?: (r: Route) => void;
  user: User;
  isGuest?: boolean;
  heartbeat: Heartbeat;
  threat: ThreatLevel;
  chatOpen: boolean;
  onToggleChat: () => void;
  onOpenCommand: () => void;
  onAdd: () => void;
  onLogout: () => void;
}

/**
 * Clean Top Telemetry & Action Bar (no duplicate horizontal nav tabs — navigation lives in the vertical pill rail).
 */
export function TopBar({
  route,
  user,
  isGuest = false,
  heartbeat,
  threat,
  chatOpen,
  onToggleChat,
  onOpenCommand,
  onAdd,
  onLogout,
}: Props) {
  const [menu, setMenu] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const { theme, toggleTheme } = useTheme();
  const t = THREAT_STYLE[threat];
  const up = heartbeat.status === "up";
  const pageTitle = NAV.find((n) => n.id === route)?.label ?? "Overview";

  useEffect(() => {
    if (!menu) return;
    const close = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setMenu(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [menu]);

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-border bg-void/90 px-4 backdrop-blur-md md:px-6">
      {/* Left: Brand + Current Section Title */}
      <div className="flex min-w-0 items-center gap-3">
        <Logo />
        <span className="hidden h-4 w-px bg-border sm:inline-block" />
        <h1 className="hidden truncate text-sm font-semibold tracking-tight text-ink-2 sm:inline-block">
          {pageTitle}
        </h1>
        {isGuest && (
          <span className="hidden rounded-full border border-emerald/30 bg-mint-soft px-2.5 py-0.5 text-[10px] font-semibold text-forest dark:bg-emerald/15 dark:text-emerald md:inline-flex">
            Guest Demo
          </span>
        )}
      </div>

      {/* Right: Search, Telemetry, AI Advisor, Add +, Theme Toggle (mobile) & User */}
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onOpenCommand}
          aria-label="Open command search"
          className="hidden items-center gap-2 rounded-full border border-border bg-card px-3.5 py-1.5 text-xs text-ink-3 shadow-card transition-colors hover:border-border-strong hover:text-ink-1 sm:inline-flex"
        >
          <Search className="h-3.5 w-3.5" />
          <span className="pr-3">Search anything</span>
          <kbd className="num rounded bg-surface px-1.5 py-0.5 text-[10px] text-ink-3">⌘K</kbd>
        </button>

        {/* Live Telemetry Pill */}
        <div
          title={`ML Scorer ${up ? "Online" : "Connecting"} · RLS Active · Threat: ${t.label}`}
          className="hidden items-center gap-2 rounded-full border border-border bg-card px-3 py-1.5 text-[11px] font-medium lg:flex"
        >
          <span className={clsx("h-1.5 w-1.5 rounded-full", up ? "bg-emerald" : "bg-warn")} />
          <span className="text-ink-2">{up ? "ML" : "..."}</span>
          {up && heartbeat.latencyMs !== null && <span className="num text-[10px] text-ink-3">{heartbeat.latencyMs}ms</span>}
          <span className="h-3 w-px bg-border" />
          <Lock className="h-3 w-3 text-emerald" />
          <span className="font-semibold" style={{ color: t.hex }}>{t.label}</span>
        </div>

        {/* AI Advisor Trigger */}
        <button
          onClick={onToggleChat}
          aria-pressed={chatOpen}
          className={clsx(
            "btn px-3.5 py-1.5 text-xs",
            chatOpen
              ? "bg-forest text-white dark:bg-emerald dark:text-void"
              : "border border-border bg-card text-ink-1 hover:border-border-strong hover:bg-surface"
          )}
        >
          <Sparkles className={clsx("h-3.5 w-3.5", chatOpen ? "text-mint dark:text-void" : "text-emerald")} />
          <span className="hidden sm:inline">AI Advisor</span>
        </button>

        <button onClick={onAdd} className="btn-primary px-3.5 py-1.5 text-xs">
          <Plus className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Add</span>
        </button>

        {/* Mobile Theme Toggle */}
        <button
          type="button"
          onClick={toggleTheme}
          aria-label={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}
          className="flex h-9 w-9 items-center justify-center rounded-full border border-border bg-card text-ink-2 md:hidden"
        >
          {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
        </button>

        {/* User Avatar Menu */}
        <div ref={ref} className="relative ml-0.5">
          <button
            onClick={() => setMenu((m) => !m)}
            aria-haspopup="menu"
            aria-expanded={menu}
            aria-label="Account menu"
            className="flex h-9 w-9 items-center justify-center rounded-full border border-border bg-forest text-xs font-bold text-white transition-transform duration-[160ms] ease-[var(--ease-out)] hover:scale-[1.03] active:scale-[0.97] dark:bg-surface dark:text-ink-1"
          >
            {user.username.slice(0, 1).toUpperCase()}
          </button>

          <AnimatePresence>
            {menu && (
              <motion.div
                role="menu"
                initial={{ opacity: 0, y: -4, scale: 0.95 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -4, scale: 0.95 }}
                transition={popoverTransition}
                className="glass-elevated origin-top-right absolute right-0 mt-2 w-56 p-1.5"
              >
                <div className="border-b border-border px-3 py-2">
                  <p className="truncate text-xs font-semibold text-ink-1">{user.username}</p>
                  <p className="truncate text-[11px] text-ink-3">{user.email}</p>
                </div>
                <div className="pt-1 space-y-0.5">
                  <button
                    role="menuitem"
                    onClick={() => {
                      toggleTheme();
                      setMenu(false);
                    }}
                    className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-ink-2 transition-colors hover:bg-surface hover:text-ink-1"
                  >
                    {theme === "light" ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
                    <span>{theme === "light" ? "Dark Mode" : "Light Mode"}</span>
                  </button>
                  <button
                    role="menuitem"
                    onClick={onLogout}
                    className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-ink-2 transition-colors hover:bg-danger/10 hover:text-danger"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    <span>{isGuest ? "Exit Guest Demo" : "Log out"}</span>
                  </button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </header>
  );
}
