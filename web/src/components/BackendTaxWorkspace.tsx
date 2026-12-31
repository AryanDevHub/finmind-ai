import clsx from "clsx";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Download,
  FlaskConical,
  RefreshCw,
  Scale,
  Search,
  ShieldAlert,
} from "lucide-react";
import { useEffect, useState } from "react";

import {
  downloadTaxAuditPack,
  useCompareTaxMutation,
  useEligibilityMutation,
  useFinancialProfile,
  useSearchTaxKnowledgeMutation,
  useSimulateScenarioMutation,
  useTaxPeriods,
  type AgeBracket,
  type ResidencyStatus,
  type TaxProfilePayload,
  type TaxRegime,
} from "@/lib/financialApi";
import { formatINR } from "@/lib/format";

function numOrNull(v: string): string | null {
  const t = v.trim();
  if (!t) return null;
  const n = Number(t.replace(/,/g, ""));
  if (!Number.isFinite(n) || n < 0) return null;
  return String(n);
}

function fmtMoney(v: string | null | undefined): string {
  if (v === null || v === undefined || v === "") return "Unknown";
  const n = Number(v);
  if (!Number.isFinite(n)) return String(v);
  return formatINR(n);
}

const ELIG_BADGE: Record<string, string> = {
  confirmed_eligible: "border-emerald/30 bg-emerald/10 text-emerald",
  potentially_eligible: "border-amber-500/30 bg-amber-500/10 text-amber-500",
  missing_evidence: "border-border bg-surface text-ink-3",
  ineligible: "border-border bg-surface/60 text-ink-4",
  unsupported: "border-danger/30 bg-danger/10 text-danger",
  requires_professional_review: "border-amber-500/40 bg-amber-500/15 text-amber-500",
};

export function BackendTaxWorkspace() {
  const [fy, setFy] = useState("FY 2025-26");
  const [selectedRegime, setSelectedRegime] = useState<TaxRegime>("new");
  const [kbQuery, setKbQuery] = useState("");
  const [exportErr, setExportErr] = useState<string | null>(null);
  const [scenNps, setScenNps] = useState("50000");
  const [scen80c, setScen80c] = useState("150000");

  const periodsQ = useTaxPeriods(true);
  const profileQ = useFinancialProfile(fy, true);
  const compareMut = useCompareTaxMutation();
  const eligMut = useEligibilityMutation();
  const simMut = useSimulateScenarioMutation();
  const kbMut = useSearchTaxKnowledgeMutation();

  const [draft, setDraft] = useState<TaxProfilePayload>({
    financial_year: fy,
    residency_status: "resident",
    age_bracket: "below_60",
    employer_sector: "unknown",
    gross_salary: null,
    basic_salary: null,
    hra_received: null,
    other_income_interest: null,
    other_income_misc: null,
    has_capital_gains: false,
    has_business_income: false,
    has_foreign_income: false,
    has_house_property_income_or_loss: false,
    annual_rent_paid: null,
    is_metro_city: null,
    deduction_80c: null,
    deduction_80d_self: null,
    deduction_80d_parents: null,
    parents_are_senior: false,
    nps_80ccd_1b: null,
    employer_nps_80ccd2: null,
    confirmed_fields: {},
    tds_paid: null,
    advance_tax_paid: null,
    self_assessment_tax_paid: null,
  });

  useEffect(() => {
    if (profileQ.data?.profile) {
      setDraft({ ...profileQ.data.profile, financial_year: fy });
    } else {
      setDraft((p) => ({ ...p, financial_year: fy }));
    }
  }, [profileQ.data, fy]);

  const activePeriod = periodsQ.data?.periods.find((p) => p.financial_year === fy);
  const isReviewPeriod = activePeriod?.status === "requires_review";

  const runCalculation = () => {
    const body = { profile: { ...draft, financial_year: fy }, allow_requires_review: isReviewPeriod };
    compareMut.mutate(body);
    eligMut.mutate({ ...body, selected_regime: selectedRegime });
  };

  const handleExport = async (format: "csv" | "json") => {
    setExportErr(null);
    try {
      await downloadTaxAuditPack({
        profile: { ...draft, financial_year: fy },
        selected_regime: selectedRegime,
        format,
        allow_requires_review: isReviewPeriod,
      });
    } catch (err) {
      setExportErr(err instanceof Error ? err.message : "Export failed.");
    }
  };

  const cmp = compareMut.data;
  const eligItems = eligMut.data?.items ?? [];

  return (
    <section className="glass-static space-y-5 p-5" aria-label="Backend deterministic tax engine workspace">
      <div className="flex flex-col justify-between gap-3 border-b border-border pb-4 lg:flex-row lg:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald/30 bg-emerald/10 px-2.5 py-0.5 text-[10px] font-semibold text-emerald">
              <Scale className="h-3 w-3" />
              Authoritative Backend Engine (Decimal / Sec 288A–B)
            </span>
            {isReviewPeriod && (
              <span className="rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 text-[10px] font-semibold text-amber-500">
                REQUIRES REVIEW — Gazette verification pending
              </span>
            )}
          </div>
          <h2 className="mt-2 text-base font-bold text-ink-1">
            Tax Regime Comparison, Eligibility & Rule Citations
          </h2>
          <p className="mt-0.5 text-[11px] text-ink-3">
            Computations execute server-side in <code className="text-ink-2">backend/financial/</code>. Missing facts stay{" "}
            <strong className="text-ink-2">unknown</strong>. Not a filed tax return or certified CA opinion.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="text-[11px] font-medium text-ink-3" htmlFor="backend-fy-select">
            Tax Year
          </label>
          <select
            id="backend-fy-select"
            value={fy}
            onChange={(e) => setFy(e.target.value)}
            className="rounded-xl border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-ink-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald"
          >
            {(periodsQ.data?.periods ?? [{ financial_year: "FY 2025-26", status: "active" }]).map((p) => (
              <option key={p.financial_year} value={p.financial_year}>
                {p.financial_year} {p.status === "requires_review" ? "(Review)" : p.status === "historical" ? "(Historical)" : ""}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={runCalculation}
            disabled={compareMut.isPending}
            className="btn-forest px-3.5 py-1.5 text-xs"
          >
            <RefreshCw className={clsx("h-3.5 w-3.5", compareMut.isPending && "animate-spin")} />
            <span>Calculate</span>
          </button>
          <button type="button" onClick={() => handleExport("csv")} className="btn-secondary px-3 py-1.5 text-xs">
            <Download className="h-3.5 w-3.5" />
            <span>CSV</span>
          </button>
          <button type="button" onClick={() => handleExport("json")} className="btn-secondary px-3 py-1.5 text-xs">
            <Download className="h-3.5 w-3.5" />
            <span>JSON</span>
          </button>
        </div>
      </div>

      {exportErr && (
        <div className="rounded-xl border border-danger/30 bg-danger/10 p-2.5 text-[11px] text-danger">{exportErr}</div>
      )}

      {/* Conflicts / Completeness Banner */}
      {profileQ.data && profileQ.data.conflicts.length > 0 && (
        <div className="rounded-2xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-ink-1">
          <div className="flex items-center gap-2 font-semibold text-amber-500">
            <ShieldAlert className="h-4 w-4" />
            <span>Material Conflicts Detected — Resolve Before Authoritative Calculation</span>
          </div>
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-[11px] text-ink-2">
            {profileQ.data.conflicts.map((c) => (
              <li key={c.field}>{c.message}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Editable Canonical Profile Inputs */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="space-y-1 text-[11px] text-ink-3">
          <span>Residency Status</span>
          <select
            value={draft.residency_status}
            onChange={(e) => setDraft({ ...draft, residency_status: e.target.value as ResidencyStatus })}
            className="w-full rounded-xl border border-border bg-surface px-2.5 py-1.5 text-xs text-ink-1"
          >
            <option value="resident">Resident Individual</option>
            <option value="nri">NRI (Unsupported)</option>
            <option value="rnor">RNOR (Unsupported)</option>
            <option value="unknown">Unknown</option>
          </select>
        </label>
        <label className="space-y-1 text-[11px] text-ink-3">
          <span>Age Bracket</span>
          <select
            value={draft.age_bracket}
            onChange={(e) => setDraft({ ...draft, age_bracket: e.target.value as AgeBracket })}
            className="w-full rounded-xl border border-border bg-surface px-2.5 py-1.5 text-xs text-ink-1"
          >
            <option value="below_60">Below 60</option>
            <option value="senior_60_79">Senior (60–79)</option>
            <option value="super_senior_80_plus">Super Senior (80+)</option>
          </select>
        </label>
        {(
          [
            ["gross_salary", "Gross Salary (₹)"],
            ["other_income_interest", "Savings/FD Interest (₹)"],
            ["tds_paid", "TDS Credit Paid (₹)"],
            ["deduction_80c", "Sec 80C Claimed (₹)"],
            ["deduction_80d_self", "Sec 80D Self (₹)"],
            ["nps_80ccd_1b", "NPS 80CCD(1B) (₹)"],
          ] as Array<[keyof TaxProfilePayload, string]>
        ).map(([key, label]) => (
          <label key={key} className="space-y-1 text-[11px] text-ink-3">
            <span>{label}</span>
            <input
              type="number"
              min="0"
              placeholder="Unknown"
              value={(draft[key] as string | null) ?? ""}
              onChange={(e) => setDraft({ ...draft, [key]: numOrNull(e.target.value) })}
              className="num w-full rounded-xl border border-border bg-surface px-2.5 py-1.5 text-xs text-ink-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald"
            />
          </label>
        ))}
      </div>

      {/* Unsupported income flags */}
      <div className="flex flex-wrap gap-4 text-[11px] text-ink-3">
        {(
          [
            ["has_capital_gains", "Has Capital Gains"],
            ["has_business_income", "Has Business/PGBP"],
            ["has_foreign_income", "Has Foreign Income"],
            ["has_house_property_income_or_loss", "Has House Property"],
          ] as const
        ).map(([flag, lbl]) => (
          <label key={flag} className="inline-flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={Boolean(draft[flag])}
              onChange={(e) => setDraft({ ...draft, [flag]: e.target.checked })}
              className="rounded border-border text-emerald"
            />
            <span>{lbl}</span>
          </label>
        ))}
      </div>

      {compareMut.error && (
        <div className="rounded-xl border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
          {(compareMut.error as Error).message}
        </div>
      )}

      {/* Backend Comparison Output */}
      {cmp && (
        <div className="space-y-4">
          {cmp.status === "unsupported" || cmp.status === "incomplete" ? (
            <div className="rounded-2xl border border-amber-500/40 bg-amber-500/10 p-4 text-xs">
              <p className="font-bold text-amber-500">
                Comparison Status: {cmp.status.toUpperCase()}
              </p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[11px] text-ink-2">
                {cmp.unsupported_reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
                {cmp.missing_fields.map((m) => (
                  <li key={m}>Missing required input: {m}</li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {[cmp.new_regime, cmp.old_regime].map((r) => {
                if (!r) return null;
                const isWinner = cmp.recommended_regime === r.regime;
                return (
                  <div
                    key={r.regime}
                    className={clsx(
                      "rounded-2xl border p-4",
                      isWinner ? "border-emerald/40 bg-emerald/5" : "border-border bg-surface/50"
                    )}
                  >
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-xs font-bold text-ink-1">{r.regime_label}</p>
                        <p className="num text-[10px] text-ink-4">
                          {r.rule_id} v{r.rule_version} · {r.calculation_id}
                        </p>
                      </div>
                      {isWinner && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald/15 px-2 py-0.5 text-[10px] font-semibold text-emerald">
                          <CheckCircle2 className="h-3 w-3" />
                          Lower Tax
                        </span>
                      )}
                    </div>
                    <p className="num mt-3 text-2xl font-extrabold text-ink-1">{fmtMoney(r.total_tax_liability)}</p>
                    <p className="num text-[11px] text-ink-3">
                      Taxable (288A): {fmtMoney(r.taxable_income_rounded_288a)} · Effective {r.effective_tax_rate_pct}%
                    </p>
                    <dl className="num mt-3 space-y-1 border-t border-border pt-2 text-[11px]">
                      <div className="flex justify-between"><dt className="text-ink-3">Standard Deduction</dt><dd>{fmtMoney(r.standard_deduction)}</dd></div>
                      <div className="flex justify-between"><dt className="text-ink-3">Chapter VI-A</dt><dd>{fmtMoney(r.chapter_via_deductions)}</dd></div>
                      <div className="flex justify-between"><dt className="text-ink-3">Slab Tax</dt><dd>{fmtMoney(r.slab_tax)}</dd></div>
                      <div className="flex justify-between"><dt className="text-ink-3">Rebate 87A / Marginal Relief</dt><dd>{fmtMoney(r.rebate_87a)} / {fmtMoney(r.rebate_marginal_relief)}</dd></div>
                      <div className="flex justify-between"><dt className="text-ink-3">Surcharge ({r.surcharge_rate_pct}%)</dt><dd>{fmtMoney(r.surcharge_final)}</dd></div>
                      <div className="flex justify-between"><dt className="text-ink-3">H&amp;E Cess (4%)</dt><dd>{fmtMoney(r.health_education_cess)}</dd></div>
                      <div className="flex justify-between border-t border-border pt-1 font-semibold"><dt>Net Payable / Refund</dt><dd>{fmtMoney(r.net_payable_or_refund)}</dd></div>
                    </dl>
                  </div>
                );
              })}
            </div>
          )}

          {cmp.warnings.length > 0 && (
            <div className="rounded-xl border border-border bg-surface/60 p-3 text-[11px] text-ink-3">
              {cmp.warnings.map((w) => (
                <p key={w} className="flex items-start gap-1.5">
                  <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0 text-amber-500" />
                  <span>{w}</span>
                </p>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Deduction Eligibility */}
      {eligItems.length > 0 && (
        <div className="space-y-2 border-t border-border pt-4">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-bold text-ink-1">Deduction Eligibility ({selectedRegime.toUpperCase()} Regime)</h3>
            <div className="flex gap-1">
              {(["new", "old"] as TaxRegime[]).map((rg) => (
                <button
                  key={rg}
                  type="button"
                  onClick={() => {
                    setSelectedRegime(rg);
                    eligMut.mutate({ profile: { ...draft, financial_year: fy }, selected_regime: rg, allow_requires_review: isReviewPeriod });
                  }}
                  className={clsx(
                    "rounded-lg px-2 py-0.5 text-[10px] font-semibold uppercase",
                    selectedRegime === rg ? "bg-emerald/15 text-emerald" : "bg-surface text-ink-4"
                  )}
                >
                  {rg}
                </button>
              ))}
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[11px]">
              <thead className="border-b border-border text-ink-4">
                <tr>
                  <th className="py-1.5 pr-3">Section</th>
                  <th className="py-1.5 pr-3">Status</th>
                  <th className="py-1.5 pr-3 text-right">Claimed / Limit</th>
                  <th className="py-1.5">Rationale &amp; Citation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {eligItems.map((it) => (
                  <tr key={it.section}>
                    <td className="py-2 pr-3 font-semibold text-ink-1">{it.section}</td>
                    <td className="py-2 pr-3">
                      <span className={clsx("inline-block rounded-full border px-2 py-0.5 text-[10px] font-medium", ELIG_BADGE[it.status] ?? "")}>
                        {it.status.replace(/_/g, " ")}
                      </span>
                    </td>
                    <td className="num py-2 pr-3 text-right text-ink-2">
                      {fmtMoney(it.claimed_amount)} / {fmtMoney(it.eligible_limit)}
                    </td>
                    <td className="py-2 text-ink-3">
                      {it.rationale} <span className="text-ink-4">({it.legal_reference})</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Isolated What-If Simulator */}
      <div className="space-y-2 border-t border-border pt-4">
        <div className="flex items-center gap-1.5 text-xs font-bold text-ink-1">
          <FlaskConical className="h-3.5 w-3.5 text-emerald" />
          <span>Isolated What-If Scenario (Never Mutates Saved Profile)</span>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <label className="text-[11px] text-ink-3">
            <span>Set Old-Regime 80C (₹)</span>
            <input
              type="number"
              value={scen80c}
              onChange={(e) => setScen80c(e.target.value)}
              className="num mt-0.5 block w-32 rounded-xl border border-border bg-surface px-2.5 py-1 text-xs text-ink-1"
            />
          </label>
          <label className="text-[11px] text-ink-3">
            <span>Set NPS 80CCD(1B) (₹)</span>
            <input
              type="number"
              value={scenNps}
              onChange={(e) => setScenNps(e.target.value)}
              className="num mt-0.5 block w-32 rounded-xl border border-border bg-surface px-2.5 py-1 text-xs text-ink-1"
            />
          </label>
          <button
            type="button"
            onClick={() =>
              simMut.mutate({
                profile: { ...draft, financial_year: fy },
                baseline_regime: selectedRegime,
                allow_requires_review: isReviewPeriod,
                change: {
                  label: "Old Regime w/ 80C + NPS",
                  regime: "old",
                  deduction_80c_set: numOrNull(scen80c),
                  nps_80ccd_1b_set: numOrNull(scenNps),
                },
              })
            }
            className="btn-secondary px-3 py-1.5 text-xs"
          >
            Simulate Scenario
          </button>
        </div>
        {simMut.data && (
          <div className="num rounded-xl border border-border bg-surface/60 p-3 text-[11px] text-ink-2">
            Baseline ({simMut.data.baseline_regime}): {fmtMoney(simMut.data.baseline_tax)} → Scenario ({simMut.data.scenario_regime}):{" "}
            {fmtMoney(simMut.data.scenario_tax)} · Delta: {fmtMoney(simMut.data.tax_delta)} · Incremental cash commitment:{" "}
            {fmtMoney(simMut.data.estimated_cash_outflow)}
          </div>
        )}
      </div>

      {/* Authoritative Tax Knowledge Search */}
      <div className="space-y-2 border-t border-border pt-4">
        <div className="flex items-center gap-1.5 text-xs font-bold text-ink-1">
          <BookOpen className="h-3.5 w-3.5 text-emerald" />
          <span>Public Tax Rule Knowledge Base (Separate from Private Docs)</span>
        </div>
        <div className="flex gap-2">
          <input
            type="text"
            value={kbQuery}
            onChange={(e) => setKbQuery(e.target.value)}
            placeholder="e.g. 87A rebate marginal relief, 80D parents, Sec 288B rounding"
            className="flex-1 rounded-xl border border-border bg-surface px-3 py-1.5 text-xs text-ink-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald"
          />
          <button
            type="button"
            onClick={() =>
              kbMut.mutate({
                query: kbQuery,
                financial_year: fy,
                include_unverified: isReviewPeriod,
              })
            }
            disabled={!kbQuery.trim() || kbMut.isPending}
            className="btn-secondary px-3 py-1.5 text-xs"
          >
            <Search className="h-3.5 w-3.5" />
            <span>Search</span>
          </button>
        </div>
        {kbMut.data && (
          <div className="space-y-2">
            <p className="text-[10px] text-ink-4">
              Backend: {kbMut.data.retrieval_backend} · pgvector status: {kbMut.data.pgvector_status}
            </p>
            {kbMut.data.hits.map((h) => (
              <div key={h.doc_id} className="rounded-xl border border-border bg-surface/50 p-3 text-[11px]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-ink-1">{h.title}</span>
                  <span className="rounded-full border border-border px-2 py-0.5 text-[10px] text-ink-4">
                    {h.section_ref} · {h.verification_status}
                  </span>
                </div>
                <p className="mt-1 text-ink-3">{h.content}</p>
                <p className="mt-1 text-[10px] text-ink-4">
                  {h.issuing_authority} · {h.legislation} · Source: {h.source_url}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
