import clsx from "clsx";
import {
  AlertTriangle,
  Calculator,
  Download,
  FlaskConical,
  Repeat,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { useState } from "react";

import { formatINR } from "@/lib/format";
import {
  computeEmergencyReserveApi,
  computeLoanSchedule,
  computePositionApi,
  detectRecurringApi,
  downloadLoanScheduleCsv,
  evaluateInsightsApi,
  simulatePlanningScenarioApi,
  type EmergencyReserveResult,
  type FinancialInsightItem,
  type FinancialPositionSnapshot,
  type LoanScheduleResult,
  type PlanningScenarioResult,
  type RecurringPattern,
} from "@/lib/planningApi";
import { useTransactions } from "@/lib/queries";

function fmt(val: string | null | undefined): string {
  if (val === null || val === undefined || val === "") return "Unknown";
  const n = Number(val);
  return Number.isFinite(n) ? formatINR(n) : String(val);
}

const SEV_STYLE: Record<string, string> = {
  critical: "border-danger/40 bg-danger/10 text-danger",
  high: "border-danger/30 bg-danger/5 text-danger",
  warning: "border-amber-500/30 bg-amber-500/10 text-amber-500",
  info: "border-border bg-surface text-ink-3",
};

export function PlanningWorkspace() {
  const { data: txs = [] } = useTransactions();
  const [reserveInput, setReserveInput] = useState("");
  const [emiInput, setEmiInput] = useState("0");
  const [position, setPosition] = useState<FinancialPositionSnapshot | null>(null);
  const [reserveRes, setReserveRes] = useState<EmergencyReserveResult | null>(null);
  const [recurring, setRecurring] = useState<RecurringPattern[]>([]);
  const [insights, setInsights] = useState<FinancialInsightItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Loan Simulator inputs
  const [principal, setPrincipal] = useState("1000000");
  const [rate, setRate] = useState("9.0");
  const [tenure, setTenure] = useState("60");
  const [extraPay, setExtraPay] = useState("0");
  const [loanRes, setLoanRes] = useState<LoanScheduleResult | null>(null);

  // Scenario Builder inputs
  const [scenSalaryPct, setScenSalaryPct] = useState("10");
  const [scenNewEmi, setScenNewEmi] = useState("0");
  const [scenPurchase, setScenPurchase] = useState("0");
  const [scenRes, setScenRes] = useState<PlanningScenarioResult | null>(null);

  const txPayload = txs.map((t) => ({
    id: t.id,
    description: t.description,
    merchant: t.merchant,
    category: t.category,
    amount: String(t.amount),
    transaction_type: t.transaction_type,
    occurred_at: t.occurred_at,
  }));

  const runAnalysis = async () => {
    setBusy(true);
    setError(null);
    try {
      const month = new Date().toISOString().slice(0, 7);
      const pos = await computePositionApi({
        transactions: txPayload,
        month_prefix: month,
        liquid_cash_reserve: reserveInput.trim() ? reserveInput.trim() : null,
        monthly_emi: emiInput.trim() || "0",
      });
      setPosition(pos);
      const [resOut, recOut, insOut] = await Promise.all([
        computeEmergencyReserveApi({
          liquid_cash_reserve: reserveInput.trim() ? reserveInput.trim() : null,
          monthly_essential_expense: pos.monthly_essential_expense.value,
          target_months: 6,
        }),
        detectRecurringApi(txPayload),
        evaluateInsightsApi({ position: pos, transactions: txPayload }),
      ]);
      setReserveRes(resOut);
      setRecurring(recOut.patterns);
      setInsights(insOut.insights);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not run planning analysis.");
    } finally {
      setBusy(false);
    }
  };

  const runLoan = async () => {
    setError(null);
    try {
      const out = await computeLoanSchedule({
        label: "Simulated Loan",
        principal: principal || "0",
        annual_interest_rate_pct: rate || "0",
        tenure_months: Math.max(1, Number(tenure) || 12),
        extra_monthly_payment: extraPay || "0",
      });
      setLoanRes(out);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Loan simulation failed.");
    }
  };

  const runScenario = async () => {
    if (!position) return;
    setError(null);
    try {
      const out = await simulatePlanningScenarioApi({
        baseline: position,
        change: {
          label: "Custom Planning Scenario",
          horizon_months: 12,
          salary_pct_change: scenSalaryPct || "0",
          new_monthly_emi: scenNewEmi || "0",
          one_time_purchase: scenPurchase || "0",
        },
      });
      setScenRes(out);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scenario simulation failed.");
    }
  };

  return (
    <section className="glass-static space-y-5 p-5" aria-label="Financial planning and action center">
      <div className="flex flex-col justify-between gap-3 border-b border-border pb-4 sm:flex-row sm:items-center">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald/30 bg-emerald/10 px-2.5 py-0.5 text-[10px] font-semibold text-emerald">
            <TrendingUp className="h-3 w-3" />
            Deterministic Financial Planning &amp; Action Center
          </span>
          <h2 className="mt-2 text-base font-bold text-ink-1">
            Cashflow Position, Reserve Runway, Loans &amp; Proactive Insights
          </h2>
          <p className="mt-0.5 text-[11px] text-ink-3">
            Computations use server-side <code className="text-ink-2">Decimal</code> math. Missing balances stay{" "}
            <strong className="text-ink-2">unknown</strong> — never inferred from incomplete transaction history.
          </p>
        </div>
        <button type="button" onClick={() => void runAnalysis()} disabled={busy} className="btn-forest px-4 py-2 text-xs">
          {busy ? "Computing…" : "Analyze Position"}
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-danger/30 bg-danger/10 p-3 text-xs text-danger">{error}</div>
      )}

      {/* Inputs for Position & Reserve */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="space-y-1 text-[11px] text-ink-3">
          <span>Liquid Cash Reserve (₹, leave blank if unknown)</span>
          <input
            type="number"
            min="0"
            placeholder="Unknown"
            value={reserveInput}
            onChange={(e) => setReserveInput(e.target.value)}
            className="num w-full rounded-xl border border-border bg-surface px-2.5 py-1.5 text-xs text-ink-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald"
          />
        </label>
        <label className="space-y-1 text-[11px] text-ink-3">
          <span>Existing Monthly EMI (₹)</span>
          <input
            type="number"
            min="0"
            value={emiInput}
            onChange={(e) => setEmiInput(e.target.value)}
            className="num w-full rounded-xl border border-border bg-surface px-2.5 py-1.5 text-xs text-ink-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald"
          />
        </label>
      </div>

      {/* Position Summary KPIs */}
      {position && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-border bg-surface/60 p-3">
            <p className="text-[10px] uppercase tracking-wider text-ink-4">Monthly Income ({position.monthly_income.provenance})</p>
            <p className="num mt-1 text-lg font-bold text-ink-1">{fmt(position.monthly_income.value)}</p>
          </div>
          <div className="rounded-2xl border border-border bg-surface/60 p-3">
            <p className="text-[10px] uppercase tracking-wider text-ink-4">Total Expense ({position.monthly_total_expense.provenance})</p>
            <p className="num mt-1 text-lg font-bold text-ink-1">{fmt(position.monthly_total_expense.value)}</p>
          </div>
          <div className="rounded-2xl border border-border bg-surface/60 p-3">
            <p className="text-[10px] uppercase tracking-wider text-ink-4">Monthly Surplus</p>
            <p className="num mt-1 text-lg font-bold text-ink-1">{fmt(position.monthly_surplus)}</p>
          </div>
          <div className="rounded-2xl border border-border bg-surface/60 p-3">
            <p className="text-[10px] uppercase tracking-wider text-ink-4">Emergency Runway</p>
            <p className="num mt-1 text-lg font-bold text-ink-1">
              {reserveRes?.months_covered ? `${reserveRes.months_covered} mo` : "Unknown"}
            </p>
            <p className="text-[10px] text-ink-4 capitalize">{reserveRes?.status ?? "unknown"}</p>
          </div>
        </div>
      )}

      {/* Proactive Insights Action Center */}
      {insights.length > 0 && (
        <div className="space-y-2 border-t border-border pt-4">
          <h3 className="flex items-center gap-1.5 text-xs font-bold text-ink-1">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
            Proactive Financial Action Center ({insights.length})
          </h3>
          <div className="grid gap-2 md:grid-cols-2">
            {insights.map((ins) => (
              <div key={ins.fingerprint} className={clsx("rounded-xl border p-3 text-[11px]", SEV_STYLE[ins.severity] ?? "")}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink-1">{ins.title}</span>
                  <span className="text-[10px] uppercase">{ins.severity}</span>
                </div>
                <p className="mt-1 text-ink-2">{ins.explanation}</p>
                <p className="mt-1 text-[10.5px] text-ink-3">Next step: {ins.suggested_action}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Recurring Patterns */}
      {recurring.length > 0 && (
        <div className="space-y-2 border-t border-border pt-4">
          <h3 className="flex items-center gap-1.5 text-xs font-bold text-ink-1">
            <Repeat className="h-3.5 w-3.5 text-emerald" />
            Detected Recurring Obligations &amp; Income ({recurring.length})
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[11px]">
              <thead className="border-b border-border text-ink-4">
                <tr>
                  <th className="py-1.5 pr-3">Merchant</th>
                  <th className="py-1.5 pr-3">Cadence</th>
                  <th className="py-1.5 pr-3 text-right">Avg Amount</th>
                  <th className="py-1.5 pr-3">Class</th>
                  <th className="py-1.5">Next Expected</th>
                </tr>
              </thead>
              <tbody className="num divide-y divide-border/50">
                {recurring.map((p) => (
                  <tr key={p.pattern_id}>
                    <td className="py-1.5 pr-3 font-medium text-ink-1 capitalize">{p.merchant_normalized}</td>
                    <td className="py-1.5 pr-3 text-ink-3">{p.cadence}</td>
                    <td className="py-1.5 pr-3 text-right text-ink-2">{fmt(p.average_amount)}</td>
                    <td className="py-1.5 pr-3 text-ink-3">{p.classification.replace(/_/g, " ")}</td>
                    <td className="py-1.5 text-ink-3">{p.next_expected_date ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Loan Simulator */}
      <div className="space-y-2 border-t border-border pt-4">
        <div className="flex items-center gap-1.5 text-xs font-bold text-ink-1">
          <Calculator className="h-3.5 w-3.5 text-emerald" />
          <span>Fixed-Rate Loan &amp; Prepayment Simulator</span>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          {[
            ["Principal (₹)", principal, setPrincipal],
            ["Annual Rate (%)", rate, setRate],
            ["Tenure (mo)", tenure, setTenure],
            ["Extra / mo (₹)", extraPay, setExtraPay],
          ].map(([lbl, val, setter]) => (
            <label key={lbl as string} className="text-[11px] text-ink-3">
              <span>{lbl as string}</span>
              <input
                type="number"
                value={val as string}
                onChange={(e) => (setter as (v: string) => void)(e.target.value)}
                className="num mt-0.5 block w-28 rounded-xl border border-border bg-surface px-2.5 py-1 text-xs text-ink-1"
              />
            </label>
          ))}
          <button type="button" onClick={() => void runLoan()} className="btn-secondary px-3 py-1.5 text-xs">
            Calculate EMI
          </button>
          <button
            type="button"
            onClick={() =>
              void downloadLoanScheduleCsv({
                label: "Simulated Loan",
                principal: principal || "0",
                annual_interest_rate_pct: rate || "0",
                tenure_months: Math.max(1, Number(tenure) || 12),
                extra_monthly_payment: extraPay || "0",
              })
            }
            className="btn-secondary px-3 py-1.5 text-xs"
          >
            <Download className="h-3.5 w-3.5" />
            <span>CSV</span>
          </button>
        </div>
        {loanRes && (
          <div className="num rounded-xl border border-border bg-surface/60 p-3 text-[11px] text-ink-2">
            EMI: <strong>{fmt(loanRes.monthly_emi)}</strong> · Total Interest: {fmt(loanRes.total_interest)} · Payoff:{" "}
            {loanRes.actual_months_to_payoff} mo
            {loanRes.months_saved_vs_base > 0 && ` (saves ${loanRes.months_saved_vs_base} mo / ${fmt(loanRes.interest_saved_vs_base)})`}
          </div>
        )}
      </div>

      {/* Scenario Builder */}
      {position && (
        <div className="space-y-2 border-t border-border pt-4">
          <div className="flex items-center gap-1.5 text-xs font-bold text-ink-1">
            <FlaskConical className="h-3.5 w-3.5 text-emerald" />
            <span>Isolated 12-Month Scenario Simulator (Never Modifies Real Records)</span>
          </div>
          <div className="flex flex-wrap items-end gap-2">
            {[
              ["Salary Change (%)", scenSalaryPct, setScenSalaryPct],
              ["New EMI / mo (₹)", scenNewEmi, setScenNewEmi],
              ["One-Time Purchase (₹)", scenPurchase, setScenPurchase],
            ].map(([lbl, val, setter]) => (
              <label key={lbl as string} className="text-[11px] text-ink-3">
                <span>{lbl as string}</span>
                <input
                  type="number"
                  value={val as string}
                  onChange={(e) => (setter as (v: string) => void)(e.target.value)}
                  className="num mt-0.5 block w-32 rounded-xl border border-border bg-surface px-2.5 py-1 text-xs text-ink-1"
                />
              </label>
            ))}
            <button type="button" onClick={() => void runScenario()} className="btn-secondary px-3 py-1.5 text-xs">
              Simulate
            </button>
          </div>
          {scenRes && (
            <div className="num rounded-xl border border-border bg-surface/60 p-3 text-[11px] text-ink-2">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald" />
                <span className="font-semibold capitalize">Signal: {scenRes.affordability_signal}</span>
                <span>· Monthly Surplus: {fmt(scenRes.baseline_monthly_surplus)} → {fmt(scenRes.scenario_monthly_surplus)}</span>
                <span>· 12-mo Impact: {fmt(scenRes.cumulative_impact)}</span>
              </div>
              {scenRes.risks.map((r) => (
                <p key={r} className="mt-1 text-amber-500">• {r}</p>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
