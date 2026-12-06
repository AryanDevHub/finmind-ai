/** Pure aggregation helpers behind the dashboard. No React, so they are trivially unit-testable. */
import { formatDay, formatINR } from "./format";
import type { Budget, Category, Transaction } from "@/types";

const monthKey = (d: Date): string => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
const sum = (xs: readonly number[]): number => xs.reduce((a, b) => a + b, 0);

export interface MonthTotals { inflow: number; outflow: number; prevInflow: number; prevOutflow: number }

export function monthTotals(txs: readonly Transaction[], now: Date = new Date()): MonthTotals {
  const cur = monthKey(now);
  const prev = monthKey(new Date(now.getFullYear(), now.getMonth() - 1, 1));
  const by = (key: string, type: Transaction["transaction_type"]) =>
    sum(txs.filter((t) => t.transaction_type === type && monthKey(new Date(t.occurred_at)) === key).map((t) => t.amount));
  return { inflow: by(cur, "income"), outflow: by(cur, "expense"), prevInflow: by(prev, "income"), prevOutflow: by(prev, "expense") };
}

/** Percentage change vs a previous value; null when there is nothing to compare against. */
export const pctChange = (cur: number, prev: number): number | null => (prev > 0 ? ((cur - prev) / prev) * 100 : null);

/** (inflow − outflow) / inflow × 100. Can be negative (overspending); 0 when there was no income. */
export const savingsRate = (inflow: number, outflow: number): number => (inflow > 0 ? ((inflow - outflow) / inflow) * 100 : 0);

export interface CategorySlice { category: Category; amount: number; pct: number }

export function categoryBreakdown(txs: readonly Transaction[], scope: "month" | "all", now: Date = new Date()): CategorySlice[] {
  const cur = monthKey(now);
  const totals = new Map<Category, number>();
  for (const t of txs) {
    if (t.transaction_type !== "expense") continue;
    if (scope === "month" && monthKey(new Date(t.occurred_at)) !== cur) continue;
    totals.set(t.category, (totals.get(t.category) ?? 0) + t.amount);
  }
  const total = sum([...totals.values()]);
  return [...totals.entries()]
    .map(([category, amount]) => ({ category, amount, pct: total ? (amount / total) * 100 : 0 }))
    .sort((a, b) => b.amount - a.amount);
}

export interface MonthFlow { key: string; month: string; inflow: number; outflow: number }

/** Last `months` calendar months (oldest first), zero-filled so the axis never has gaps. */
export function flowByMonth(txs: readonly Transaction[], months = 6, now: Date = new Date()): MonthFlow[] {
  const out: MonthFlow[] = [];
  for (let i = months - 1; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    const key = monthKey(d);
    const inMonth = txs.filter((t) => monthKey(new Date(t.occurred_at)) === key);
    out.push({
      key,
      month: d.toLocaleString("en-IN", { month: "short" }),
      inflow: sum(inMonth.filter((t) => t.transaction_type === "income").map((t) => t.amount)),
      outflow: sum(inMonth.filter((t) => t.transaction_type === "expense").map((t) => t.amount)),
    });
  }
  return out;
}

export interface SeriesPoint { date: string; value: number }

/** Cumulative net (income − expense) per day over the last `days`, starting from the balance before the window. */
export function cumulativeNet(txs: readonly Transaction[], days = 45, now: Date = new Date()): SeriesPoint[] {
  const dayStart = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const startMs = dayStart(now) - (days - 1) * 86_400_000;
  const signed = (t: Transaction) => (t.transaction_type === "income" ? t.amount : -t.amount);
  let running = sum(txs.filter((t) => dayStart(new Date(t.occurred_at)) < startMs).map(signed));
  const perDay = new Map<number, number>();
  for (const t of txs) {
    const k = dayStart(new Date(t.occurred_at));
    if (k >= startMs) perDay.set(k, (perDay.get(k) ?? 0) + signed(t));
  }
  const out: SeriesPoint[] = [];
  for (let i = 0; i < days; i++) {
    const k = startMs + i * 86_400_000;
    running += perDay.get(k) ?? 0;
    out.push({ date: formatDay(new Date(k)), value: running });
  }
  return out;
}

/** Cumulative amount per day for the last `days` (sparkline). */
export function sparkline(txs: readonly Transaction[], type: Transaction["transaction_type"], days = 14, now: Date = new Date()): number[] {
  const dayStart = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const startMs = dayStart(now) - (days - 1) * 86_400_000;
  const buckets = new Array<number>(days).fill(0);
  for (const t of txs) {
    if (t.transaction_type !== type) continue;
    const idx = Math.round((dayStart(new Date(t.occurred_at)) - startMs) / 86_400_000);
    if (idx >= 0 && idx < days) buckets[idx] = (buckets[idx] ?? 0) + t.amount;
  }
  let run = 0;
  return buckets.map((v) => (run += v));
}

// ───────────────────────────── Phase 5: Period Analytics & Insights ─────────────────────────────
export type DateRangePreset = "7d" | "30d" | "90d" | "month" | "all" | "custom";

export interface DateWindow {
  preset: DateRangePreset;
  start: Date;
  end: Date;
  prevStart: Date | null;
  prevEnd: Date | null;
  calendarDays: number;
  label: string;
}

const startOfDay = (d: Date): Date => new Date(d.getFullYear(), d.getMonth(), d.getDate(), 0, 0, 0, 0);
const endOfDay = (d: Date): Date => new Date(d.getFullYear(), d.getMonth(), d.getDate(), 23, 59, 59, 999);
const validAmt = (v: number): number => (Number.isFinite(v) ? v : 0);

export function resolveDateWindow(
  preset: DateRangePreset,
  customStart?: string,
  customEnd?: string,
  txs: readonly Transaction[] = [],
  now: Date = new Date()
): DateWindow {
  const todayEnd = endOfDay(now);
  if (preset === "7d" || preset === "30d" || preset === "90d") {
    const days = preset === "7d" ? 7 : preset === "30d" ? 30 : 90;
    const start = startOfDay(new Date(now.getFullYear(), now.getMonth(), now.getDate() - (days - 1)));
    const prevEnd = new Date(start.getTime() - 1);
    const prevStart = startOfDay(new Date(prevEnd.getFullYear(), prevEnd.getMonth(), prevEnd.getDate() - (days - 1)));
    return {
      preset,
      start,
      end: todayEnd,
      prevStart,
      prevEnd,
      calendarDays: days,
      label: `Last ${days} days`,
    };
  }
  if (preset === "month") {
    const start = new Date(now.getFullYear(), now.getMonth(), 1, 0, 0, 0, 0);
    const prevStart = new Date(now.getFullYear(), now.getMonth() - 1, 1, 0, 0, 0, 0);
    const prevEnd = new Date(start.getTime() - 1);
    const calendarDays = Math.max(1, Math.floor((todayEnd.getTime() - start.getTime()) / 86_400_000) + 1);
    return {
      preset,
      start,
      end: todayEnd,
      prevStart,
      prevEnd,
      calendarDays,
      label: "This month",
    };
  }
  if (preset === "custom" && customStart && customEnd) {
    const s = startOfDay(new Date(`${customStart}T00:00:00`));
    const e = endOfDay(new Date(`${customEnd}T00:00:00`));
    if (!Number.isNaN(s.getTime()) && !Number.isNaN(e.getTime()) && s <= e) {
      const days = Math.max(1, Math.round((startOfDay(e).getTime() - startOfDay(s).getTime()) / 86_400_000) + 1);
      const prevEnd = new Date(s.getTime() - 1);
      const prevStart = startOfDay(new Date(prevEnd.getTime() - (days - 1) * 86_400_000));
      return {
        preset,
        start: s,
        end: e,
        prevStart,
        prevEnd,
        calendarDays: days,
        label: `${customStart} to ${customEnd}`,
      };
    }
  }

  // "all"
  const times = txs.map((t) => new Date(t.occurred_at).getTime()).filter((ms) => Number.isFinite(ms));
  const minStart = times.length ? startOfDay(new Date(Math.min(...times))) : startOfDay(now);
  const calendarDays = Math.max(1, Math.round((startOfDay(todayEnd).getTime() - minStart.getTime()) / 86_400_000) + 1);
  return {
    preset: "all",
    start: minStart,
    end: todayEnd,
    prevStart: null,
    prevEnd: null,
    calendarDays,
    label: "All time",
  };
}

export function filterTransactionsByWindow(txs: readonly Transaction[], start: Date, end: Date): Transaction[] {
  const s = start.getTime();
  const e = end.getTime();
  return txs.filter((t) => {
    const ms = new Date(t.occurred_at).getTime();
    return Number.isFinite(ms) && ms >= s && ms <= e;
  });
}

export interface PeriodKPIs {
  totalIncome: number;
  totalExpenses: number;
  netCashFlow: number;
  transactionCount: number;
  avgDailySpending: number;
  savingsRate: number | null;
  prevIncome: number | null;
  prevExpenses: number | null;
  prevNetCashFlow: number | null;
  prevTransactionCount: number | null;
  prevAvgDailySpending: number | null;
  hasPrevData: boolean;
}

export function computePeriodKPIs(allTxs: readonly Transaction[], win: DateWindow): PeriodKPIs {
  const cur = filterTransactionsByWindow(allTxs, win.start, win.end);
  const totalIncome = sum(cur.filter((t) => t.transaction_type === "income").map((t) => validAmt(t.amount)));
  const totalExpenses = sum(cur.filter((t) => t.transaction_type === "expense").map((t) => validAmt(t.amount)));
  const netCashFlow = totalIncome - totalExpenses;
  const transactionCount = cur.length;
  const avgDailySpending = totalExpenses / Math.max(1, win.calendarDays);
  const rate = totalIncome > 0 ? (netCashFlow / totalIncome) * 100 : null;

  if (!win.prevStart || !win.prevEnd) {
    return {
      totalIncome,
      totalExpenses,
      netCashFlow,
      transactionCount,
      avgDailySpending,
      savingsRate: rate,
      prevIncome: null,
      prevExpenses: null,
      prevNetCashFlow: null,
      prevTransactionCount: null,
      prevAvgDailySpending: null,
      hasPrevData: false,
    };
  }

  const prev = filterTransactionsByWindow(allTxs, win.prevStart, win.prevEnd);
  const hasPrevData = prev.length > 0;
  if (!hasPrevData) {
    return {
      totalIncome,
      totalExpenses,
      netCashFlow,
      transactionCount,
      avgDailySpending,
      savingsRate: rate,
      prevIncome: null,
      prevExpenses: null,
      prevNetCashFlow: null,
      prevTransactionCount: null,
      prevAvgDailySpending: null,
      hasPrevData: false,
    };
  }

  const prevIncome = sum(prev.filter((t) => t.transaction_type === "income").map((t) => validAmt(t.amount)));
  const prevExpenses = sum(prev.filter((t) => t.transaction_type === "expense").map((t) => validAmt(t.amount)));
  return {
    totalIncome,
    totalExpenses,
    netCashFlow,
    transactionCount,
    avgDailySpending,
    savingsRate: rate,
    prevIncome,
    prevExpenses,
    prevNetCashFlow: prevIncome - prevExpenses,
    prevTransactionCount: prev.length,
    prevAvgDailySpending: prevExpenses / Math.max(1, win.calendarDays),
    hasPrevData: true,
  };
}

export function categoryBreakdownForList(txs: readonly Transaction[]): CategorySlice[] {
  const totals = new Map<Category, number>();
  for (const t of txs) {
    if (t.transaction_type !== "expense") continue;
    const amt = validAmt(t.amount);
    if (amt <= 0) continue;
    totals.set(t.category, (totals.get(t.category) ?? 0) + amt);
  }
  const total = sum([...totals.values()]);
  return [...totals.entries()]
    .map(([category, amount]) => ({ category, amount, pct: total ? (amount / total) * 100 : 0 }))
    .sort((a, b) => b.amount - a.amount);
}

export interface DailySpendPoint {
  date: string;
  isoDate: string;
  amount: number;
  isSpike: boolean;
}

export function dailySpendSeries(txs: readonly Transaction[], start: Date, end: Date): DailySpendPoint[] {
  const sDay = startOfDay(start);
  const eDay = startOfDay(end);
  const totalDays = Math.min(365, Math.max(1, Math.round((eDay.getTime() - sDay.getTime()) / 86_400_000) + 1));

  const totals = new Map<string, number>();
  const anomalyDays = new Set<string>();
  const keyFor = (d: Date) =>
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

  for (const t of txs) {
    if (t.transaction_type !== "expense") continue;
    const dt = new Date(t.occurred_at);
    if (Number.isNaN(dt.getTime())) continue;
    const k = keyFor(dt);
    totals.set(k, (totals.get(k) ?? 0) + validAmt(t.amount));
    if (t.is_anomaly) anomalyDays.add(k);
  }

  const nonZero = [...totals.values()].filter((v) => v > 0);
  const mean = nonZero.length >= 5 ? sum(nonZero) / nonZero.length : 0;
  const std =
    nonZero.length >= 5
      ? Math.sqrt(sum(nonZero.map((v) => (v - mean) ** 2)) / nonZero.length)
      : 0;
  const spikeThreshold = nonZero.length >= 5 && std > 0 ? mean + 2 * std : Infinity;

  const out: DailySpendPoint[] = [];
  for (let i = 0; i < totalDays; i++) {
    const d = new Date(sDay.getFullYear(), sDay.getMonth(), sDay.getDate() + i);
    const iso = keyFor(d);
    const amt = totals.get(iso) ?? 0;
    out.push({
      date: formatDay(d),
      isoDate: iso,
      amount: amt,
      isSpike: anomalyDays.has(iso) || amt > spikeThreshold,
    });
  }
  return out;
}

export interface MerchantSummary {
  merchant: string;
  totalAmount: number;
  count: number;
}

export function topMerchants(txs: readonly Transaction[], limit = 6): MerchantSummary[] {
  const map = new Map<string, { totalAmount: number; count: number }>();
  for (const t of txs) {
    if (t.transaction_type !== "expense") continue;
    const name = (t.merchant ?? "").trim();
    if (!name) continue;
    const cur = map.get(name) ?? { totalAmount: 0, count: 0 };
    cur.totalAmount += validAmt(t.amount);
    cur.count += 1;
    map.set(name, cur);
  }
  return [...map.entries()]
    .map(([merchant, v]) => ({ merchant, ...v }))
    .sort((a, b) => b.totalAmount - a.totalAmount)
    .slice(0, limit);
}

export function buildFinancialInsights(
  kpis: PeriodKPIs,
  categories: readonly CategorySlice[],
  periodTxs: readonly Transaction[],
  budgets: readonly Budget[]
): string[] {
  if (periodTxs.length === 0) return [];
  const insights: string[] = [];

  if (categories.length > 0) {
    const top = categories[0]!;
    insights.push(`Your highest spending category in this period is ${top.category} (${top.pct.toFixed(0)}% of expenses).`);
  }

  if (kpis.hasPrevData && kpis.prevExpenses != null && kpis.prevExpenses > 0) {
    const diffPct = ((kpis.totalExpenses - kpis.prevExpenses) / kpis.prevExpenses) * 100;
    if (Math.abs(diffPct) >= 1) {
      insights.push(
        `Your spending ${diffPct >= 0 ? "increased" : "decreased"} by ${Math.abs(diffPct).toFixed(0)}% compared with the previous equivalent period.`
      );
    }
  }

  const expenses = periodTxs.filter((t) => t.transaction_type === "expense" && validAmt(t.amount) > 0);
  if (expenses.length > 0) {
    const largest = expenses.reduce((a, b) => (b.amount > a.amount ? b : a));
    insights.push(`Your largest expense during this period was ${formatINR(largest.amount)} (${largest.merchant || largest.description}).`);
  }

  if (budgets.length > 0) {
    const totalLimit = sum(budgets.map((b) => validAmt(b.limit_amount)));
    const totalSpent = sum(budgets.map((b) => validAmt(b.spent_amount)));
    if (totalLimit > 0) {
      const pct = (totalSpent / totalLimit) * 100;
      insights.push(`You have used ${pct.toFixed(0)}% of your total monthly budget (${formatINR(totalSpent)} of ${formatINR(totalLimit)}).`);
    }
  }

  if (kpis.totalIncome > 0) {
    if (kpis.netCashFlow >= 0) {
      insights.push(`Your income exceeded expenses by ${formatINR(kpis.netCashFlow)} during the selected period.`);
    } else {
      insights.push(`Your expenses exceeded income by ${formatINR(Math.abs(kpis.netCashFlow))} during the selected period.`);
    }
  }

  return insights;
}
