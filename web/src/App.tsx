import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";

import { AuthScreen } from "@/components/AuthScreen";
import { Dashboard } from "@/components/Dashboard";
import type { InspectionTarget } from "@/components/InspectionDrawer";
import { Logo } from "@/components/Logo";
import { Sidebar } from "@/components/Sidebar";
import { TopBar } from "@/components/TopBar";
import { RouteFallback } from "@/components/ui/RouteFallback";
import { useToast } from "@/components/ui/Toast";
import { useFraudAlerts } from "@/hooks/useFraudAlerts";
import { useHashRoute, type Route } from "@/hooks/useHashRoute";
import { useHeartbeat } from "@/hooks/useHeartbeat";
import { useAuth } from "@/lib/auth";
import { useBankConnections } from "@/lib/bankSync";
import { quickTransition } from "@/lib/motion";
import { useDeleteTransaction, useTransactions } from "@/lib/queries";
import { computeFraudMetrics, THREAT_STYLE } from "@/lib/risk";
import type { ToolStep, Transaction, User } from "@/types";

// Route-level & overlay code splitting: ordinary users never eagerly download Tax, Planning, or Admin Data Ops.
const TransactionsView = lazy(() => import("@/components/TransactionsView").then((m) => ({ default: m.TransactionsView })));
const AIIntelligenceView = lazy(() => import("@/components/AIIntelligenceView").then((m) => ({ default: m.AIIntelligenceView })));
const BudgetView = lazy(() => import("@/components/BudgetView").then((m) => ({ default: m.BudgetView })));
const InsightsView = lazy(() => import("@/components/InsightsView").then((m) => ({ default: m.InsightsView })));
const TaxCaView = lazy(() => import("@/components/TaxCaView").then((m) => ({ default: m.TaxCaView })));
import { BankConnectCard } from "@/components/BankConnectCard";
const DataEngineeringDashboard = lazy(() => import("@/components/DataEngineeringDashboard").then((m) => ({ default: m.DataEngineeringDashboard })));
const AddTransactionPanel = lazy(() => import("@/components/AddTransactionPanel").then((m) => ({ default: m.AddTransactionPanel })));
const AIChatDrawer = lazy(() => import("@/components/AIChatDrawer").then((m) => ({ default: m.AIChatDrawer })));
const CommandPalette = lazy(() => import("@/components/CommandPalette").then((m) => ({ default: m.CommandPalette })));
const InspectionDrawer = lazy(() => import("@/components/InspectionDrawer").then((m) => ({ default: m.InspectionDrawer })));
const UpiPayModal = lazy(() => import("@/components/UpiPayModal").then((m) => ({ default: m.UpiPayModal })));

const ROUTE_TITLES: Record<Route, string> = {
  dashboard: "Overview",
  transactions: "Activity",
  intelligence: "AI Intelligence",
  budgets: "Budgets",
  insights: "Analytics & Planning",
  ca: "Tax & Documents",
  bank: "Bank Sync",
  "data-engineering": "Data Ops (Admin)",
};

function Shell({ user, isGuest = false }: { user: User; isGuest?: boolean }) {
  const { logout } = useAuth();
  const [route, go] = useHashRoute();
  const [addOpen, setAddOpen] = useState(false);
  const [upiOpen, setUpiOpen] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [docked, setDocked] = useState(false);
  const [inspectTarget, setInspectTarget] = useState<InspectionTarget | null>(null);
  const heartbeat = useHeartbeat();
  const { data: txs } = useTransactions();
  const del = useDeleteTransaction();
  const toast = useToast();
  const isAdmin = !isGuest && user.role === "admin";

  // Keep browser tab title synchronized and close stale inspection drawer on route change.
  useEffect(() => {
    document.title = `${ROUTE_TITLES[route]} — FinMind AI`;
    setInspectTarget(null);
  }, [route]);

  // Real-time fraud alerts over WebSocket. Only mounted while logged in (no-op in guest mode).
  useFraudAlerts();

  const { data: bankConns, isLoading: bankLoading, refetch: refetchBank } = useBankConnections();

  const threat = useMemo(() => computeFraudMetrics(txs ?? []).threat, [txs]);
  const t = THREAT_STYLE[threat];
  const openAdd = useCallback(() => setAddOpen(true), []);
  const openChat = useCallback(() => setChatOpen(true), []);
  const closeChat = useCallback(() => setChatOpen(false), []);
  const toggleDock = useCallback(() => setDocked((d) => !d), []);
  const openCmd = useCallback(() => setCmdOpen(true), []);
  const inspectTx = useCallback((tx: Transaction) => setInspectTarget({ kind: "transaction", tx }), []);
  const inspectSql = useCallback((step: ToolStep) => setInspectTarget({ kind: "sql", step }), []);

  // Keyboard shortcuts: ⌘K / Ctrl+K for command search; N (new tx) & A (advisor) ignored inside inputs.
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((o) => !o);
        return;
      }
      const el = e.target as HTMLElement | null;
      if (
        !el ||
        cmdOpen ||
        e.metaKey ||
        e.ctrlKey ||
        e.altKey ||
        /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) ||
        el.isContentEditable
      ) {
        return;
      }
      if (e.key === "n") {
        e.preventDefault();
        setAddOpen(true);
      }
      if (e.key === "a") {
        e.preventDefault();
        setChatOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [cmdOpen]);

  return (
    <div className="min-h-screen bg-void">
      {/* Keyboard skip link for WCAG 2.2 AA navigation */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[80] focus:rounded-lg focus:bg-forest focus:px-4 focus:py-2 focus:text-xs focus:font-semibold focus:text-white focus:shadow-modal dark:focus:bg-mint dark:focus:text-forest"
      >
        Skip to main content
      </a>

      {/* Global threat hairline at top */}
      <div
        aria-hidden
        className="fixed inset-x-0 top-0 z-[60] h-[2px] transition-colors duration-200"
        style={{ backgroundColor: t.hex }}
      />

      <TopBar
        route={route}
        onNavigate={go}
        user={user}
        isGuest={isGuest}
        heartbeat={heartbeat}
        threat={threat}
        chatOpen={chatOpen}
        onToggleChat={() => setChatOpen((o) => !o)}
        onOpenCommand={openCmd}
        onAdd={openAdd}
        onLogout={() => void logout()}
      />

      <div className={`mx-auto flex max-w-[1480px] gap-4 px-3 pb-28 pt-4 md:px-6 md:pb-10 ${chatOpen && docked ? "lg:pr-[440px]" : ""}`}>
        <Sidebar route={route} onNavigate={go} isAdmin={isAdmin} />

        <main id="main-content" tabIndex={-1} className="min-w-0 flex-1 focus:outline-none">
          <Suspense fallback={<RouteFallback label={`Loading ${ROUTE_TITLES[route]}`} />}>
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={route}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={quickTransition}
              >
                {route === "dashboard" && (
                  <Dashboard
                    onAdd={openAdd}
                    onUpiPay={() => setUpiOpen(true)}
                    goTo={go}
                    onInspect={inspectTx}
                    onOpenChat={openChat}
                    onInspectSql={inspectSql}
                    username={user.username}
                  />
                )}
                {route === "bank" && (
                  <div className="mx-auto max-w-4xl">
                    <BankConnectCard
                      connections={bankConns}
                      isLoading={bankLoading}
                      onRefresh={() => void refetchBank()}
                    />
                  </div>
                )}
                {route === "transactions" && <TransactionsView onInspect={inspectTx} />}
                {route === "intelligence" && (
                  <AIIntelligenceView
                    isGuest={isGuest}
                    transactions={txs ?? []}
                    onOpenCompactDrawer={openChat}
                  />
                )}
                {route === "budgets" && <BudgetView />}
                {route === "insights" && <InsightsView />}
                {route === "ca" && <TaxCaView onOpenChat={openChat} userId={user.id} isGuest={isGuest} />}
                {route === "data-engineering" && (
                  isAdmin ? (
                    <DataEngineeringDashboard />
                  ) : (
                    <section
                      role="alert"
                      className="mx-auto max-w-lg rounded-2xl border border-danger/30 bg-card p-6 text-center shadow-card"
                    >
                      <h1 className="text-base font-semibold text-ink-1">Administrator Access Required</h1>
                      <p className="mt-2 text-xs leading-relaxed text-ink-3">
                        Data Ops exposes warehouse-wide pipeline metadata and compute triggers reserved for authorized administrators.
                        Backend authorization strictly enforces this boundary.
                      </p>
                      <button type="button" onClick={() => go("dashboard")} className="btn-secondary mt-4">
                        Return to Overview
                      </button>
                    </section>
                  )
                )}
              </motion.div>
            </AnimatePresence>
          </Suspense>
        </main>
      </div>

      <Suspense fallback={null}>
        {addOpen && <AddTransactionPanel open={addOpen} onClose={() => setAddOpen(false)} />}
        {upiOpen && <UpiPayModal open={upiOpen} onClose={() => setUpiOpen(false)} />}
        {chatOpen && (
          <AIChatDrawer
            open={chatOpen}
            docked={docked}
            onClose={closeChat}
            onToggleDock={toggleDock}
            onInspectSql={inspectSql}
            transactions={txs ?? []}
            userId={user.id}
            isGuest={isGuest}
          />
        )}
        {cmdOpen && (
          <CommandPalette
            open={cmdOpen}
            onClose={() => setCmdOpen(false)}
            onNavigate={go}
            onAdd={openAdd}
            onToggleChat={() => setChatOpen((o) => !o)}
            onInspectTx={inspectTx}
            transactions={txs ?? []}
          />
        )}
        {inspectTarget && (
          <InspectionDrawer
            target={inspectTarget}
            onClose={() => setInspectTarget(null)}
            onDeleteTransaction={(id) =>
              del.mutate(id, {
                onSuccess: () => toast.push({ tone: "info", title: "Transaction deleted" }),
                onError: () => toast.push({ tone: "error", title: "Couldn't delete", body: "Nothing was changed." }),
              })
            }
          />
        )}
      </Suspense>
    </div>
  );
}

export default function App() {
  const { state } = useAuth();
  const content =
    state.status === "loading" ? (
      <div className="grid min-h-screen place-items-center bg-void" role="status" aria-label="Loading FinMind AI">
        <motion.div animate={{ opacity: [0.4, 1, 0.4] }} transition={{ duration: 1.6, repeat: Infinity }}>
          <Logo />
        </motion.div>
      </div>
    ) : state.status === "anon" ? (
      <AuthScreen />
    ) : (
      <Shell user={state.user} isGuest={state.isGuest} />
    );

  return <MotionConfig reducedMotion="user">{content}</MotionConfig>;
}
