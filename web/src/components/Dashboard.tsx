import clsx from "clsx";
import { motion } from "framer-motion";
import {
  AlertCircle,
  ArrowRight,
  Building2,
  Calendar,
  Eye,
  EyeOff,
  Plus,
  PlusCircle,
  QrCode,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";

import type { Route } from "@/hooks/useHashRoute";
import { useBankConnections } from "@/lib/bankSync";
import { formatINR } from "@/lib/format";
import {
  buildFinancialInsights,
  categoryBreakdownForList,
  computePeriodKPIs,
  cumulativeNet,
  dailySpendSeries,
  filterTransactionsByWindow,
  flowByMonth,
  pctChange,
  resolveDateWindow,
  sparkline,
  topMerchants,
  type DateRangePreset,
} from "@/lib/metrics";
import { container, item } from "@/lib/motion";
import { TRANSACTION_FETCH_LIMIT, useBudgets, useDeleteTransaction, useTransactions } from "@/lib/queries";
import { computeFraudMetrics, THREAT_STYLE } from "@/lib/risk";
import type { Category, ToolStep, Transaction } from "@/types";
import { BankConnectCard } from "./BankConnectCard";
import { CashflowMatrix } from "./charts/CashflowMatrix";
import { CategoryDonut } from "./charts/CategoryDonut";
import { DailySpendBars } from "./charts/DailySpendBars";
import { FlowBars } from "./charts/FlowBars";
import { SavingsArea } from "./charts/SavingsArea";
import { FinancialInsightsCard } from "./FinancialInsightsCard";
import { MetricCard } from "./MetricCard";
import { ProgressRing } from "./ProgressRing";
import { Sparkline } from "./Sparkline";
import { TransactionLedger } from "./TransactionLedger";
import { GlassCard } from "./ui/GlassCard";
import { Skeleton } from "./ui/Skeleton";

const DATE_PRESETS: { id: DateRangePreset; label: string }[] = [
  { id: "7d", label: "7D" },
  { id: "30d", label: "30D" },
  { id: "90d", label: "90D" },
  { id: "month", label: "This Month" },
  { id: "all", label: "All Time" },
  { id: "custom", label: "Custom" },
];

function Section({ title, aside, children, className }: { title: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <GlassCard variants={item} className={clsx("p-5", className)}>
      <div className="mb-4 flex items-center justify-between gap-3">
        <h3 className="label">{title}</h3>
        {aside}
      </div>
      {children}
    </GlassCard>
  );
}

interface DashboardProps {
  onAdd: () => void;
  onUpiPay?: () => void;
  goTo: (r: Route) => void;
  onInspect?: (tx: Transaction) => void;
  onOpenChat?: () => void;
  onInspectSql?: (step: ToolStep) => void;
  username?: string;
}

/** Personal Financial Analytics & Executive Telemetry Dashboard */
export function Dashboard({ onAdd, onUpiPay, goTo, onInspect, onOpenChat, username }: DashboardProps) {
  const displayName = username?.split(" ")[0] || "there";
  const { data: txs = [], isPending, isError, refetch } = useTransactions();
  const { data: budgets = [] } = useBudgets();
  const { data: bankConns, isLoading: bankLoading, refetch: refetchBank } = useBankConnections();
  const del = useDeleteTransaction();

  const [preset, setPreset] = useState<DateRangePreset>("month");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<Category | null>(null);
  const [selectedMerchant, setSelectedMerchant] = useState<string | null>(null);
  const [flowMode, setFlowMode] = useState<"matrix" | "bars">("matrix");
  const [balanceHidden, setBalanceHidden] = useState(false);
  const [alertDismissed, setAlertDismissed] = useState(false);

  const d = useMemo(() => {
    const now = new Date();
    const win = resolveDateWindow(preset, customStart, customEnd, txs, now);
    const periodTxs = filterTransactionsByWindow(txs, win.start, win.end);
    const kpis = computePeriodKPIs(txs, win);
    const slices = categoryBreakdownForList(periodTxs);
    const dailySpend = dailySpendSeries(periodTxs, win.start, win.end);
    const merchants = topMerchants(periodTxs, 6);
    const insights = buildFinancialInsights(kpis, slices, periodTxs, budgets);
    const bankTxs = periodTxs.filter((t) => t.source === "bank_sync");
    const fraud = computeFraudMetrics(bankTxs, now);

    return {
      now,
      win,
      periodTxs,
      kpis,
      slices,
      dailySpend,
      merchants,
      insights,
      fraud,
      flow: flowByMonth(txs, 6, now),
      net: cumulativeNet(periodTxs, Math.min(90, Math.max(7, win.calendarDays)), win.end),
      inSpark: sparkline(periodTxs, "income", Math.min(30, Math.max(7, win.calendarDays)), win.end),
      outSpark: sparkline(periodTxs, "expense", Math.min(30, Math.max(7, win.calendarDays)), win.end),
    };
  }, [txs, budgets, preset, customStart, customEnd]);

  if (isError) {
    return (
      <GlassCard className="grid place-items-center gap-3 py-16 text-center">
        <AlertCircle className="h-8 w-8 text-danger" />
        <p className="font-semibold text-ink-1">Could not load financial data</p>
        <button className="btn-secondary" onClick={() => void refetch()}>
          Retry Connection
        </button>
      </GlassCard>
    );
  }

  if (isPending) {
    return (
      <div className="space-y-4">
        <div className="grid gap-4 lg:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-[220px] rounded-2xl" />
          ))}
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-[280px] rounded-2xl" />
          <Skeleton className="h-[280px] rounded-2xl" />
        </div>
      </div>
    );
  }

  if (txs.length === 0) {
    return (
      <div className="space-y-5">
        <motion.div variants={item}>
          <BankConnectCard
            connections={bankConns}
            isLoading={bankLoading}
            onRefresh={() => void refetchBank()}
          />
        </motion.div>

        <GlassCard className="grid place-items-center gap-4 px-6 py-14 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-border bg-surface">
            <Building2 className="h-6 w-6 text-emerald" />
          </div>
          <div className="max-w-md space-y-1">
            <h2 className="text-lg font-bold tracking-tight text-ink-1">No transactions recorded yet</h2>
            <p className="text-xs leading-relaxed text-ink-3">
              Connect your bank account via the RBI Account Aggregator protocol above, or record a transaction manually.
            </p>
          </div>
          <button className="btn-primary" onClick={onAdd}>
            <PlusCircle className="h-3.5 w-3.5" />
            <span>Add Manual Transaction</span>
          </button>
        </GlassCard>
      </div>
    );
  }

  const { kpis, fraud, win } = d;
  const threat = THREAT_STYLE[fraud.threat];
  const rateVal = kpis.savingsRate ?? 0;
  const rateColor = kpis.savingsRate == null ? "#64748B" : rateVal >= 20 ? "#10B981" : rateVal >= 0 ? "#F59E0B" : "#EF4444";

  const incomeDelta = kpis.hasPrevData && kpis.prevIncome != null ? pctChange(kpis.totalIncome, kpis.prevIncome) : null;
  const expenseDelta = kpis.hasPrevData && kpis.prevExpenses != null ? pctChange(kpis.totalExpenses, kpis.prevExpenses) : null;
  const avgDailyDelta =
    kpis.hasPrevData && kpis.prevExpenses != null
      ? pctChange(kpis.avgDailySpending, kpis.prevExpenses / win.calendarDays)
      : null;

  const toggleCategory = (cat: Category) => {
    setSelectedCategory((prev) => (prev === cat ? null : cat));
  };

  const toggleMerchant = (m: string) => {
    setSelectedMerchant((prev) => (prev === m ? null : m));
  };

  const activeBanks = (bankConns ?? []).filter((c) => c.status === "ACTIVE").length;

  return (
    <motion.div variants={container} initial="hidden" animate="show" className="space-y-4">
      {/* Date Range & Period Header */}
      <motion.div variants={item} className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs text-ink-2">
          <Calendar className="h-3.5 w-3.5 text-emerald" />
          <span className="font-semibold text-ink-1">{win.label}</span>
          <span className="num text-[11px] text-ink-3">
            · {kpis.transactionCount.toLocaleString()} txns
            {txs.length >= TRANSACTION_FETCH_LIMIT && " (cap 1,000)"}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap gap-1 rounded-full border border-border bg-card p-1 text-[11px] font-medium shadow-card">
            {DATE_PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => setPreset(p.id)}
                aria-pressed={preset === p.id}
                className={clsx(
                  "rounded-full px-3 py-1 transition-colors",
                  preset === p.id ? "bg-forest text-white dark:bg-ink-1 dark:text-void" : "text-ink-3 hover:text-ink-1"
                )}
              >
                {p.label}
              </button>
            ))}
          </div>

          {preset === "custom" && (
            <div className="flex items-center gap-1.5 text-xs">
              <input
                type="date"
                aria-label="Start date"
                value={customStart}
                onChange={(e) => setCustomStart(e.target.value)}
                className="num rounded-full border border-border bg-card px-3 py-1 text-[11px] text-ink-1"
              />
              <span className="text-ink-4">→</span>
              <input
                type="date"
                aria-label="End date"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
                className="num rounded-full border border-border bg-card px-3 py-1 text-[11px] text-ink-1"
              />
            </div>
          )}
        </div>
      </motion.div>

      {/* Row 1: Hero Balance + 2x2 KPI Bento */}
      <div className="grid gap-4 xl:grid-cols-[0.95fr_1.65fr]">
        {/* Hero Net Balance Card */}
        <motion.div variants={item} className="hero-card flex flex-col justify-between overflow-hidden p-5 sm:p-6">
          <div className="pointer-events-none absolute -right-8 -top-8 h-36 w-36 rounded-full bg-emerald-500/10 blur-2xl" />
          <div className="relative">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-mint-soft text-xs font-bold text-forest dark:bg-emerald/20 dark:text-emerald">
                  {displayName.slice(0, 1).toUpperCase()}
                </span>
                <div>
                  <p className="text-sm font-semibold text-ink-1">Hi, {displayName}</p>
                  <p className="text-[11px] text-ink-3">Personal & Corporate Telemetry</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setBalanceHidden((h) => !h)}
                aria-label={balanceHidden ? "Show balance" : "Hide balance"}
                title={balanceHidden ? "Show balance" : "Hide balance"}
                className="rounded-full border border-border bg-surface p-2 text-ink-3 transition-colors hover:text-ink-1 dark:border-white/10 dark:bg-black/25"
              >
                {balanceHidden ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              </button>
            </div>

            <div className="mt-5">
              <p className="label">Net Cash Flow</p>
              <p className="num mt-1 text-3xl font-extrabold tracking-tight text-ink-1 sm:text-[34px]">
                {balanceHidden ? "₹••,•••" : formatINR(kpis.netCashFlow)}
              </p>
              <p className="num mt-1 text-xs text-ink-3">
                {balanceHidden ? "Balance hidden" : `${kpis.netCashFlow >= 0 ? "+" : ""}${formatINR(kpis.netCashFlow)} · ${win.label.toLowerCase()}`}
              </p>
            </div>
          </div>

          <div className="relative mt-5 grid grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={() => (onUpiPay ? onUpiPay() : goTo("bank"))}
              className="btn-forest py-2.5 text-xs dark:border dark:border-white/10 dark:bg-white/10 dark:hover:bg-white/15"
            >
              <QrCode className="h-3.5 w-3.5" />
              <span>UPI Pay</span>
            </button>
            <button type="button" onClick={onAdd} className="btn-primary py-2.5 text-xs">
              <Plus className="h-3.5 w-3.5" />
              <span>Add</span>
            </button>
          </div>

          {/* Mini Telemetry Tiles */}
          <div className="relative mt-5 grid grid-cols-2 gap-2.5 border-t border-border pt-4 dark:border-white/10">
            <button
              type="button"
              onClick={() => goTo("bank")}
              className="rounded-2xl border border-border bg-surface p-3 text-left transition-colors hover:border-border-strong dark:border-white/10 dark:bg-black/25"
            >
              <p className="text-[10px] font-semibold uppercase tracking-wider text-ink-3">Linked Banks</p>
              <p className="num mt-1 text-base font-bold text-ink-1">{activeBanks} Active</p>
              <p className="mt-0.5 text-[10px] text-emerald">RBI AA Protocol</p>
            </button>
            <div className="rounded-2xl border border-border bg-surface p-3 dark:border-white/10 dark:bg-black/25">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-ink-3">Avg Daily</p>
              <p className="num mt-1 text-base font-bold text-ink-1">
                {balanceHidden ? "₹•••" : formatINR(kpis.avgDailySpending)}
              </p>
              <p className="num mt-0.5 text-[10px] text-ink-3">
                {avgDailyDelta == null ? `${win.calendarDays}d window` : `${avgDailyDelta >= 0 ? "+" : ""}${avgDailyDelta.toFixed(0)}% vs prev`}
              </p>
            </div>
          </div>
        </motion.div>

        {/* 2x2 KPI Grid */}
        <div className="grid gap-4 sm:grid-cols-2">
          <MetricCard
            highlight
            label={preset === "month" ? "Monthly Inflow" : "Total Income"}
            value={kpis.totalIncome}
            format={formatINR}
            color="#0F291E"
            delta={{ pct: incomeDelta, good: "up" }}
            hint={incomeDelta == null ? "prev: N/A" : "vs prev period"}
            footer={<Sparkline data={d.inSpark} color="#0F291E" />}
          />
          <MetricCard
            label={preset === "month" ? "Monthly Outflow" : "Total Expenses"}
            value={kpis.totalExpenses}
            format={formatINR}
            color="#64748B"
            delta={{ pct: expenseDelta, good: "down" }}
            hint={expenseDelta == null ? "prev: N/A" : "vs prev period"}
            footer={<Sparkline data={d.outSpark} color="#64748B" />}
          />
          <MetricCard
            label="Savings Rate"
            value={rateVal}
            format={(n) => (kpis.savingsRate == null ? "N/A" : `${n.toFixed(1)}%`)}
            color={rateColor}
            hint={kpis.savingsRate == null ? "no income in period" : `${formatINR(kpis.netCashFlow)} net saved`}
            visual={<ProgressRing value={Math.max(0, rateVal)} color={rateColor} label="Savings rate" />}
          />
          <MetricCard
            label="ML Fraud Alerts"
            value={fraud.flaggedCount}
            format={(n) => String(Math.round(n))}
            color={threat.hex}
            pulse={fraud.threat !== "clear"}
            hint={
              <span className="num">
                {fraud.recentFlagged} flagged · {formatINR(fraud.amountAtRisk)} at risk
              </span>
            }
            visual={
              <span
                className="flex h-11 w-11 items-center justify-center rounded-xl border border-border"
                style={{ background: `${threat.hex}14`, color: threat.hex }}
                aria-label={`Threat level: ${threat.label}`}
              >
                {fraud.threat === "clear" ? <ShieldCheck className="h-5 w-5" /> : <ShieldAlert className="h-5 w-5" />}
              </span>
            }
          />
        </div>
      </div>

      {/* Dismissible FinMind AI Real-Time Defense Alert Strip */}
      {!alertDismissed && (
        <motion.div variants={item} className="glass-static relative border-l-4 border-l-emerald p-4">
          <button
            type="button"
            onClick={() => setAlertDismissed(true)}
            aria-label="Dismiss alert"
            className="absolute right-3 top-3 rounded-full p-1 text-ink-3 hover:bg-surface hover:text-ink-1"
          >
            <X className="h-3.5 w-3.5" />
          </button>
          <div className="flex items-start gap-3 pr-6">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-emerald/15 text-emerald">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <p className="text-xs font-bold text-emerald">FinMind AI • Real-Time Defense</p>
              <p className="mt-0.5 text-xs leading-relaxed text-ink-2">
                {fraud.flaggedCount > 0
                  ? `${fraud.flaggedCount} flagged transaction(s) (${formatINR(fraud.amountAtRisk)} at risk) detected across ${activeBanks} linked account(s).`
                  : `All ${activeBanks} linked account(s) clear — 0 active fraud threats in ${win.label.toLowerCase()}.`}
              </p>
              {onOpenChat && (
                <button
                  type="button"
                  onClick={onOpenChat}
                  className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-semibold text-emerald hover:underline"
                >
                  <span>Ask AI Advisor</span>
                  <ArrowRight className="h-3 w-3" />
                </button>
              )}
            </div>
          </div>
        </motion.div>
      )}

      {/* Row 2: Category Drill-Down Donut & Cashflow Matrix / 6-Month Bars */}
      <div className="grid gap-4 xl:grid-cols-[1.05fr_1fr]">
        <Section
          title={`Spending by Category · ${win.label}`}
          aside={
            selectedCategory && (
              <button
                type="button"
                onClick={() => setSelectedCategory(null)}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald hover:underline"
              >
                <X className="h-3 w-3" /> {selectedCategory}
              </button>
            )
          }
        >
          {d.slices.length ? (
            <CategoryDonut
              data={d.slices}
              selectedCategory={selectedCategory}
              onSelectCategory={toggleCategory}
            />
          ) : (
            <p className="py-12 text-center text-xs text-ink-3">No expenses recorded in this period.</p>
          )}
        </Section>

        <Section
          title={flowMode === "matrix" ? "Cashflow Density · Mon–Sun" : "Income vs Expenses · 6-Month Cash Flow"}
          aside={
            <div className="flex rounded-full border border-border bg-surface p-0.5 text-[10.5px] font-semibold">
              <button
                type="button"
                onClick={() => setFlowMode("matrix")}
                className={clsx(
                  "rounded-full px-2.5 py-0.5 transition-colors",
                  flowMode === "matrix" ? "bg-forest text-white dark:bg-ink-1 dark:text-void" : "text-ink-3 hover:text-ink-1"
                )}
              >
                Matrix
              </button>
              <button
                type="button"
                onClick={() => setFlowMode("bars")}
                className={clsx(
                  "rounded-full px-2.5 py-0.5 transition-colors",
                  flowMode === "bars" ? "bg-forest text-white dark:bg-ink-1 dark:text-void" : "text-ink-3 hover:text-ink-1"
                )}
              >
                6-Month
              </button>
            </div>
          }
        >
          {flowMode === "matrix" ? <CashflowMatrix transactions={d.periodTxs} /> : <FlowBars data={d.flow} />}
        </Section>
      </div>

      {/* Row 3: Daily Spending Trend & Cumulative Cash Flow */}
      <div className="grid gap-4 xl:grid-cols-2">
        <Section title={`Daily Spending Trend · ${win.label}`}>
          {d.dailySpend.some((p) => p.amount > 0) ? (
            <DailySpendBars data={d.dailySpend} />
          ) : (
            <p className="py-12 text-center text-xs text-ink-3">No daily expenses in this period.</p>
          )}
        </Section>

        <Section title={`Cumulative Cash Flow · ${win.label}`}>
          <SavingsArea data={d.net} />
        </Section>
      </div>

      {/* Row 4: Bank Account Connection Status */}
      <motion.div variants={item}>
        <BankConnectCard
          connections={bankConns}
          isLoading={bankLoading}
          onRefresh={() => void refetchBank()}
        />
      </motion.div>

      {/* Row 5: Smart Financial Insights, Top Merchants & Budget Utilization */}
      <FinancialInsightsCard
        insights={d.insights}
        merchants={d.merchants}
        budgets={budgets}
        selectedMerchant={selectedMerchant}
        onSelectMerchant={toggleMerchant}
        goTo={goTo}
      />

      {/* Row 6: Transaction Activity Table with Chart Drill-Down */}
      <motion.section variants={item}>
        <div className="mb-2.5 flex items-center justify-between px-1">
          <h3 className="label">Transaction Activity · {win.label}</h3>
          <button
            onClick={() => goTo("transactions")}
            className="inline-flex items-center gap-1 text-xs font-semibold text-ink-1 transition-colors hover:text-emerald"
          >
            <span>Full Ledger</span>
            <ArrowRight className="h-3 w-3" />
          </button>
        </div>
        <TransactionLedger
          transactions={d.periodTxs}
          onDelete={(id) => del.mutate(id)}
          onInspect={onInspect}
          categoryFilter={selectedCategory}
          merchantFilter={selectedMerchant}
          onClearExternalFilters={() => {
            setSelectedCategory(null);
            setSelectedMerchant(null);
          }}
        />
      </motion.section>
    </motion.div>
  );
}
