/** Typed API client for Phase 5 deterministic Financial Planning & Proactive Insights (/api/planning/*). */
import { API_BASE, api, session } from "./api";

export interface SourcedDecimal {
  value: string | null;
  provenance: "verified" | "extracted" | "user_entered" | "estimated" | "unknown";
  note?: string | null;
}

export interface FinancialPositionSnapshot {
  as_of_date: string;
  currency: string;
  monthly_income: SourcedDecimal;
  monthly_essential_expense: SourcedDecimal;
  monthly_discretionary_expense: SourcedDecimal;
  monthly_total_expense: SourcedDecimal;
  monthly_surplus: string | null;
  savings_rate_pct: string | null;
  essential_expense_ratio_pct: string | null;
  debt_service_ratio_pct: string | null;
  liquid_cash_reserve: SourcedDecimal;
  total_monthly_emi: string;
  transfers_excluded_count: number;
  refunds_netted_amount: string;
  missing_fields: string[];
  assumptions: string[];
}

export interface LoanScheduleResult {
  label: string;
  principal: string;
  annual_interest_rate_pct: string;
  tenure_months: number;
  monthly_emi: string;
  actual_months_to_payoff: number;
  total_interest: string;
  total_payment: string;
  months_saved_vs_base: number;
  interest_saved_vs_base: string;
  assumptions: string[];
}

export interface EmergencyReserveResult {
  months_covered: string | null;
  target_months: number;
  target_amount: string | null;
  shortfall_or_surplus: string | null;
  status: "strong" | "adequate" | "low" | "critical" | "unknown";
  assumptions: string[];
}

export interface PlanningScenarioResult {
  label: string;
  horizon_months: number;
  baseline_monthly_surplus: string | null;
  scenario_monthly_surplus: string | null;
  monthly_surplus_delta: string | null;
  baseline_cumulative_surplus: string | null;
  scenario_cumulative_surplus: string | null;
  cumulative_impact: string | null;
  inflation_adjusted_cumulative: string | null;
  reserve_months_after_purchase: string | null;
  affordability_signal: "comfortable" | "tight" | "deficit" | "unknown";
  assumptions: string[];
  risks: string[];
}

export interface RecurringPattern {
  pattern_id: string;
  merchant_normalized: string;
  direction: "expense" | "income";
  cadence: string;
  average_amount: string;
  occurrence_count: number;
  last_seen_date: string;
  next_expected_date: string | null;
  classification: string;
  amount_increased_pct: string | null;
}

export interface FinancialInsightItem {
  fingerprint: string;
  event_type: string;
  severity: "info" | "warning" | "high" | "critical";
  period_label: string;
  impact_amount: string | null;
  title: string;
  explanation: string;
  suggested_action: string;
}

export const computeLoanSchedule = (json: {
  label: string;
  principal: string;
  annual_interest_rate_pct: string;
  tenure_months: number;
  extra_monthly_payment: string;
}) => api<LoanScheduleResult>("/api/planning/loans/schedule", { method: "POST", json });

export const computeEmergencyReserveApi = (json: {
  liquid_cash_reserve: string | null;
  monthly_essential_expense: string | null;
  target_months: number;
}) => api<EmergencyReserveResult>("/api/planning/emergency-reserve", { method: "POST", json });

export const computePositionApi = (json: {
  transactions: Array<Record<string, unknown>>;
  month_prefix?: string;
  liquid_cash_reserve?: string | null;
  monthly_emi?: string;
}) => api<FinancialPositionSnapshot>("/api/planning/position", { method: "POST", json });

export const detectRecurringApi = (transactions: Array<Record<string, unknown>>) =>
  api<{ patterns: RecurringPattern[]; count: number }>("/api/planning/recurring/detect", {
    method: "POST",
    json: { transactions },
  });

export const evaluateInsightsApi = (json: {
  position: FinancialPositionSnapshot;
  transactions: Array<Record<string, unknown>>;
}) =>
  api<{ insights: FinancialInsightItem[]; count: number }>("/api/planning/insights/evaluate", {
    method: "POST",
    json,
  });

export const simulatePlanningScenarioApi = (json: {
  baseline: FinancialPositionSnapshot;
  change: Record<string, unknown>;
}) => api<PlanningScenarioResult>("/api/planning/scenarios/simulate", { method: "POST", json });

export async function downloadLoanScheduleCsv(loan: {
  label: string;
  principal: string;
  annual_interest_rate_pct: string;
  tenure_months: number;
  extra_monthly_payment: string;
}): Promise<void> {
  const token = session.token;
  const res = await fetch(`${API_BASE}/api/planning/loans/schedule/csv`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(loan),
  });
  if (!res.ok) throw new Error(`CSV export failed (${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "finmind-amortization-schedule.csv";
  a.click();
  URL.revokeObjectURL(url);
}
