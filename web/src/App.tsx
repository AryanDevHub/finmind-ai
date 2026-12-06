import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useMemo, useState } from "react";

import { AddTransactionPanel } from "@/components/AddTransactionPanel";
import { AIChatDrawer } from "@/components/AIChatDrawer";
import { AuthScreen } from "@/components/AuthScreen";
import { BankConnectCard } from "@/components/BankConnectCard";
import { BudgetView } from "@/components/BudgetView";
import { CommandPalette } from "@/components/CommandPalette";
import { Dashboard } from "@/components/Dashboard";
import { DataEngineeringDashboard } from "@/components/DataEngineeringDashboard";
import { InspectionDrawer, type InspectionTarget } from "@/components/InspectionDrawer";
import { InsightsView } from "@/components/InsightsView";
import { Logo } from "@/components/Logo";
import { NAV, Sidebar } from "@/components/Sidebar";
import { TopBar } from "@/components/TopBar";
import { TransactionsView } from "@/components/TransactionsView";
import { useToast } from "@/components/ui/Toast";
import { useFraudAlerts } from "@/hooks/useFraudAlerts";
import { useHashRoute } from "@/hooks/useHashRoute";
import { useHeartbeat } from "@/hooks/useHeartbeat";
import { useAuth } from "@/lib/auth";
import { useBankConnections } from "@/lib/bankSync";
import { quickTransition } from "@/lib/motion";
import { useDeleteTransaction, useTransactions } from "@/lib/queries";
import { computeFraudMetrics, THREAT_STYLE } from "@/lib/risk";
import type { ToolStep, Transaction, User } from "@/types";

function Shell({ user }: { user: User }) {
  const { logout } = useAuth();
  const [route, go] = useHashRoute();
  const [collapsed, setCollapsed] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [docked, setDocked] = useState(false);
  const [inspectTarget, setInspectTarget] = useState<InspectionTarget | null>(null);
  const heartbeat = useHeartbeat();
  const { data: txs } = useTransactions();
  const del = useDeleteTransaction();
  const toast = useToast();

  // Real-time fraud alerts over WebSocket. Only mounted while logged in.
  useFraudAlerts();

  const { data: bankConns, isLoading: bankLoading, refetch: refetchBank } = useBankConnections();

  const threat = useMemo(() => computeFraudMetrics(txs ?? []).threat, [txs]);
  const t = THREAT_STYLE[threat];
  const openAdd = useCallback(() => setAddOpen(true), []);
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

  const title = NAV.find((n) => n.id === route)?.label ?? "Command Center";

  return (
    <div className="flex min-h-screen bg-void">
      {/* Global threat hairline at top */}
      <div
        aria-hidden
        className="fixed inset-x-0 top-0 z-[60] h-[2px] transition-colors duration-200"
        style={{ backgroundColor: t.hex }}
      />
      <Sidebar
        route={route}
        onNavigate={go}
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((c) => !c)}
      />
      <div className={`flex min-w-0 flex-1 flex-col transition-[padding] duration-200 ${chatOpen && docked ? "lg:pr-[420px]" : ""}`}>
        <TopBar
          title={title}
          user={user}
          heartbeat={heartbeat}
          threat={threat}
          chatOpen={chatOpen}
          onToggleChat={() => setChatOpen((o) => !o)}
          onOpenCommand={openCmd}
          onAdd={openAdd}
          onLogout={() => void logout()}
        />
        <main className="mx-auto w-full max-w-[1400px] flex-1 p-4 pb-28 md:p-6 md:pb-10">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={route}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={quickTransition}
            >
              {route === "dashboard" && <Dashboard onAdd={openAdd} goTo={go} onInspect={inspectTx} />}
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
              {route === "budgets" && <BudgetView />}
              {route === "insights" && <InsightsView />}
              {route === "data-engineering" && <DataEngineeringDashboard />}
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
      <AddTransactionPanel open={addOpen} onClose={() => setAddOpen(false)} />
      <AIChatDrawer
        open={chatOpen}
        docked={docked}
        onClose={closeChat}
        onToggleDock={toggleDock}
        onInspectSql={inspectSql}
      />
      <CommandPalette
        open={cmdOpen}
        onClose={() => setCmdOpen(false)}
        onNavigate={go}
        onAdd={openAdd}
        onToggleChat={() => setChatOpen((o) => !o)}
        onInspectTx={inspectTx}
        transactions={txs ?? []}
      />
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
    </div>
  );
}

export default function App() {
  const { state } = useAuth();
  if (state.status === "loading") {
    return (
      <div className="grid min-h-screen place-items-center bg-void">
        <motion.div animate={{ opacity: [0.4, 1, 0.4] }} transition={{ duration: 1.6, repeat: Infinity }}>
          <Logo />
        </motion.div>
      </div>
    );
  }
  if (state.status === "anon") return <AuthScreen />;
  return <Shell user={state.user} />;
}
