import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { Dashboard } from "@/components/Dashboard";
import { ToastProvider } from "@/components/ui/Toast";
import * as apiModule from "@/lib/api";
import {
  buildFinancialInsights,
  computePeriodKPIs,
  resolveDateWindow,
  topMerchants,
} from "@/lib/metrics";
import { tx } from "./factories";

beforeEach(() => {
  window.matchMedia = ((q: string) => ({
    matches: q.includes("reduce"),
    media: q,
    onchange: null,
    addListener() {},
    removeListener() {},
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia;
  vi.restoreAllMocks();
});

const wrap = (ui: ReactNode) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>{ui}</ToastProvider>
    </QueryClientProvider>
  );
};

describe("Phase 5 Financial Metrics", () => {
  it("computes Net Cash Flow, Savings Rate, Avg Daily Spending, and N/A when prior period has no data", () => {
    const now = new Date(2026, 11, 10, 12, 0, 0);
    const txs = [
      tx({ id: "1", transaction_type: "income", category: "Salary", amount: 10000, occurred_at: new Date(2026, 11, 5).toISOString() }),
      tx({ id: "2", transaction_type: "expense", category: "Food", merchant: "Swiggy", amount: 2000, occurred_at: new Date(2026, 11, 6).toISOString() }),
    ];
    const win = resolveDateWindow("month", undefined, undefined, txs, now);
    const kpis = computePeriodKPIs(txs, win);

    expect(kpis.totalIncome).toBe(10000);
    expect(kpis.totalExpenses).toBe(2000);
    expect(kpis.netCashFlow).toBe(8000);
    expect(kpis.savingsRate).toBeCloseTo(80.0);
    expect(kpis.avgDailySpending).toBeCloseTo(2000 / win.calendarDays);
    expect(kpis.hasPrevData).toBe(false);
    expect(kpis.prevExpenses).toBeNull();
  });

  it("returns null savingsRate when income is zero and builds insights safely", () => {
    const now = new Date(2026, 11, 10, 12, 0, 0);
    const txs = [
      tx({ id: "1", transaction_type: "expense", category: "Shopping", merchant: "Amazon", amount: 1500, occurred_at: now.toISOString() }),
    ];
    const win = resolveDateWindow("7d", undefined, undefined, txs, now);
    const kpis = computePeriodKPIs(txs, win);
    expect(kpis.savingsRate).toBeNull();

    const merchants = topMerchants(txs);
    expect(merchants[0]).toEqual({ merchant: "Amazon", totalAmount: 1500, count: 1 });

    const insights = buildFinancialInsights(kpis, [{ category: "Shopping", amount: 1500, pct: 100 }], txs, []);
    expect(insights.some((i) => i.includes("Shopping"))).toBe(true);
    expect(insights.some((i) => i.includes("Amazon"))).toBe(true);
  });
});

describe("Phase 5 Enhanced Dashboard", () => {
  it("renders KPIs, insights, budget utilization, and drills down on category & merchant clicks", async () => {
    const nowIso = new Date().toISOString();
    const oldIso = new Date(Date.now() - 120 * 86_400_000).toISOString();

    const txs = [
      tx({ id: "t1", description: "Payroll", transaction_type: "income", category: "Salary", amount: 80000, occurred_at: nowIso }),
      tx({ id: "t2", description: "Dinner order", merchant: "Swiggy", transaction_type: "expense", category: "Food", amount: 1200, occurred_at: nowIso }),
      tx({ id: "t3", description: "Cab ride", merchant: "Uber", transaction_type: "expense", category: "Transport", amount: 450, occurred_at: nowIso }),
      tx({ id: "t4", description: "Old flight", merchant: "IndiGo", transaction_type: "expense", category: "Transport", amount: 6500, occurred_at: oldIso }),
    ];

    vi.spyOn(apiModule, "api").mockImplementation(async (path: string) => {
      if (path.startsWith("/transactions/me")) return txs;
      if (path.startsWith("/budgets/me")) {
        return [{ category: "Food", month: "2026-12", limit_amount: 5000, spent_amount: 1200, percent_used: 24, over_budget: false }];
      }
      if (path.startsWith("/api/bank/connections")) return [];
      return [];
    });

    wrap(<Dashboard onAdd={vi.fn()} goTo={vi.fn()} />);

    expect(await screen.findByText("Monthly Inflow")).toBeInTheDocument();
    expect(screen.getByText("Your Financial Insights")).toBeInTheDocument();
    expect(screen.getByText(/Budget Utilization · Current Month/i)).toBeInTheDocument();
    expect(screen.getByText("24% used")).toBeInTheDocument();

    // Old transaction is excluded in "This Month" default, visible when switching to "All Time"
    expect(screen.queryByText("Old flight")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "All Time" }));
    expect(await screen.findByText("Total Income")).toBeInTheDocument();
    expect(await screen.findByText("Old flight")).toBeInTheDocument();

    // Category drill-down via CategoryDonut legend button
    const catList = screen.getByRole("list", { name: "Spending by category" });
    const foodCatBtn = within(catList).getByRole("button", { name: /Food/i });
    await userEvent.click(foodCatBtn);
    expect(await screen.findByText("Category: Food")).toBeInTheDocument();
    expect(screen.getByText("Dinner order")).toBeInTheDocument();
    expect(screen.queryByText("Cab ride")).toBeNull();

    // Clear filters restores all transactions
    await userEvent.click(screen.getByRole("button", { name: /Clear filters/i }));
    expect(await screen.findByText("Cab ride")).toBeInTheDocument();

    // Merchant drill-down via Top Merchants
    const uberBtn = screen.getByRole("button", { name: /Uber\s*1\s*tx/i });
    await userEvent.click(uberBtn);
    await waitFor(() => {
      expect(screen.getByText("Merchant: Uber")).toBeInTheDocument();
    });
  });

  it("handles empty and error states cleanly", async () => {
    vi.spyOn(apiModule, "api").mockRejectedValueOnce(new Error("Network down"));
    wrap(<Dashboard onAdd={vi.fn()} goTo={vi.fn()} />);
    expect(await screen.findByText(/Could not load financial data/i)).toBeInTheDocument();
  });
});
