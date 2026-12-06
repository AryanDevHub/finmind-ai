import clsx from "clsx";
import { motion } from "framer-motion";
import { AlertCircle, ArrowRight, Building2, Calendar, PlusCircle, ShieldAlert, ShieldCheck, X } from "lucide-react";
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
import type { Category, Transaction } from "@/types";
import { BankConnectCard } from "./BankConnectCard";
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

/** Personal Financial Analytics & Executive Telemetry Dashboard */
export function Dashboard({ onAdd, goTo, onInspect }: { onAdd: () => void; goTo: (r: Route) => void; onInspect?: (tx: Transaction) => void }) {
  const { data: txs = [], isPending, isError, refetch } = useTransactions();
  const { data: budgets = [] } = useBudgets();
  const { data: bankConns, isLoading: bankLoading, refetch: refetchBank } = useBankConnections();
  const del = useDeleteTransaction();

  const [preset, setPreset] = useState<DateRangePreset>("month");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<Category | null>(null);
  const [selectedMerchant, setSelectedMerchant] = useState<string | null>(null);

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
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-[120px] rounded-xl" />
          ))}
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-[300px] rounded-xl" />
          <Skeleton className="h-[300px] rounded-xl" />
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
          <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-border bg-surface">
            <Building2 className="h-6 w-6 text-brand" />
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
  const rateColor = kpis.savingsRate == null ? "#71717A" : rateVal >= 20 ? "#10B981" : rateVal >= 0 ? "#F59E0B" : "#EF4444";

  const toggleCategory = (cat: Category) => {
    setSelectedCategory((prev) => (prev === cat ? null : cat));
  };
  const toggleMerchant = (merch: string) => {
    setSelectedMerchant((prev) => (prev === merch ? null : merch));
  };

  const incomeDelta = kpis.hasPrevData && kpis.prevIncome != null ? pctChange(kpis.totalIncome, kpis.prevIncome) : null;
  const expenseDelta = kpis.hasPrevData && kpis.prevExpenses != null ? pctChange(kpis.totalExpenses, kpis.prevExpenses) : null;
  const avgDailyDelta =
    kpis.hasPrevData && kpis.prevAvgDailySpending != null ? pctChange(kpis.avgDailySpending, kpis.prevAvgDailySpending) : null;
  const isTruncated = txs.length >= TRANSACTION_FETCH_LIMIT;

  return (
    <motion.div variants={container} initial="hidden" animate="show" className="space-y-4">
      {isTruncated && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-amber-400/30 bg-amber-400/10 px-4 py-2.5 text-xs text-amber-300"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>
            Partial dataset: displaying the most recent {TRANSACTION_FETCH_LIMIT.toLocaleString()} transactions. Totals and charts reflect this window only.
          </span>
        </div>
      )}
      {/* Date-Range Filter Bar */}
      <motion.div variants={item} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card px-4 py-3">
        <div className="flex items-center gap-2 text-xs text-ink-2">
          <Calendar className="h-3.5 w-3.5 text-emerald" />
          <span className="font-medium text-ink-1">{win.label}</span>
          <span className="num text-[11px] text-ink-4">({win.calendarDays}d)</span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap gap-1 rounded-md border border-border bg-void p-0.5 text-[11px] font-medium">
            {DATE_PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => setPreset(p.id)}
                aria-pressed={preset === p.id}
                className={clsx(
                  "rounded px-2.5 py-1 transition-colors",
                  preset === p.id ? "border border-border-strong bg-surface text-ink-1" : "border border-transparent text-ink-3 hover:text-ink-1"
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
                className="num rounded border border-border bg-void px-2 py-1 text-[11px] text-ink-1"
              />
              <span className="text-ink-4">→</span>
              <input
                type="date"
                aria-label="End date"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
                className="num rounded border border-border bg-void px-2 py-1 text-[11px] text-ink-1"
              />
            </div>
          )}
        </div>
      </motion.div>

      {/* Financial Overview KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <MetricCard
          label={preset === "month" ? "Monthly Inflow" : "Total Income"}
          value={kpis.totalIncome}
          format={formatINR}
          color="#10B981"
          delta={{ pct: incomeDelta, good: "up" }}
          hint={incomeDelta == null ? "prev period: N/A" : "vs previous period"}
          footer={<Sparkline data={d.inSpark} color="#10B981" />}
        />
        <MetricCard
          label={preset === "month" ? "Monthly Outflow" : "Total Expenses"}
          value={kpis.totalExpenses}
          format={formatINR}
          color="#A1A1AA"
          delta={{ pct: expenseDelta, good: "down" }}
          hint={expenseDelta == null ? "prev period: N/A" : "vs previous period"}
          footer={<Sparkline data={d.outSpark} color="#A1A1AA" />}
        />
        <MetricCard
          label="Net Cash Flow"
          value={kpis.netCashFlow}
          format={formatINR}
          color={kpis.netCashFlow >= 0 ? "#10B981" : "#EF4444"}
          hint={
            <span className="num">
              {kpis.netCashFlow >= 0 ? "surplus" : "deficit"} · {kpis.transactionCount.toLocaleString()} txns
            </span>
          }
        />
        <MetricCard
          label="Avg Daily Spending"
          value={kpis.avgDailySpending}
          format={formatINR}
          color="#F59E0B"
          delta={{ pct: avgDailyDelta, good: "down" }}
          hint={avgDailyDelta == null ? `across ${win.calendarDays} calendar days · prev: N/A` : `across ${win.calendarDays} days`}
        />
        <MetricCard
          label="Savings Rate"
          value={rateVal}
          format={(n) => (kpis.savingsRate == null ? "N/A" : `${n.toFixed(1)}%`)}
          color={rateColor}
          hint={kpis.savingsRate == null ? "no income in selected period" : `${formatINR(kpis.netCashFlow)} net saved`}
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
              {fraud.recentFlagged} flagged · {formatINR(fraud.amountAtRisk)} at risk · bank-synced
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

      {/* Preserved Bank Account Connection Status */}
      <motion.div variants={item}>
        <BankConnectCard
          connections={bankConns}
          isLoading={bankLoading}
          onRefresh={() => void refetchBank()}
        />
      </motion.div>

      {/* Interactive Visualizations Row 1: Category Drill-Down + Income vs Expenses */}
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
            <p className="py-14 text-center text-xs text-ink-3">No expenses recorded in this period.</p>
          )}
        </Section>

        <Section title="Income vs Expenses · 6-Month Cash Flow">
          <FlowBars data={d.flow} />
        </Section>
      </div>

      {/* Interactive Visualizations Row 2: Daily Spending Spikes + Cumulative Cash Flow */}
      <div className="grid gap-4 xl:grid-cols-2">
        <Section title={`Daily Spending Trend · ${win.label}`}>
          {d.dailySpend.some((p) => p.amount > 0) ? (
            <DailySpendBars data={d.dailySpend} />
          ) : (
            <p className="py-14 text-center text-xs text-ink-3">No daily expenses in this period.</p>
          )}
        </Section>

        <Section title={`Cumulative Cash Flow · ${win.label}`}>
          <SavingsArea data={d.net} />
        </Section>
      </div>

      {/* Smart Financial Insights, Top Merchants (clickable), and Budget Utilization */}
      <FinancialInsightsCard
        insights={d.insights}
        merchants={d.merchants}
        budgets={budgets}
        selectedMerchant={selectedMerchant}
        onSelectMerchant={toggleMerchant}
        goTo={goTo}
      />

      {/* Transaction Activity Section with Chart Drill-Down Filtering */}
      <motion.section variants={item}>
        <div className="mb-2.5 flex items-center justify-between px-1">
          <h3 className="label">Transaction Activity · {win.label}</h3>
          <button
            onClick={() => goTo("transactions")}
            className="inline-flex items-center gap-1 text-xs font-semibold text-brand transition-colors hover:text-brand-hover"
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
