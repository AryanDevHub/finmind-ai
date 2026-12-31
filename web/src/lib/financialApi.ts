/** Typed client & React Query hooks for Phase 3 authoritative backend Tax Engine (/api/financial/*). */
import { useMutation, useQuery } from "@tanstack/react-query";

import { API_BASE, api, session } from "./api";

export type TaxRegime = "new" | "old";
export type ResidencyStatus = "resident" | "nri" | "rnor" | "unknown";
export type AgeBracket = "below_60" | "senior_60_79" | "super_senior_80_plus";

export interface TaxProfilePayload {
  financial_year: string;
  residency_status: ResidencyStatus;
  age_bracket: AgeBracket;
  employer_sector: "private" | "government" | "unknown";
  gross_salary: string | null;
  basic_salary: string | null;
  hra_received: string | null;
  other_income_interest: string | null;
  other_income_misc: string | null;
  has_capital_gains: boolean;
  has_business_income: boolean;
  has_foreign_income: boolean;
  has_house_property_income_or_loss: boolean;
  annual_rent_paid: string | null;
  is_metro_city: boolean | null;
  deduction_80c: string | null;
  deduction_80d_self: string | null;
  deduction_80d_parents: string | null;
  parents_are_senior: boolean;
  nps_80ccd_1b: string | null;
  employer_nps_80ccd2: string | null;
  confirmed_fields: Record<string, boolean>;
  tds_paid: string | null;
  advance_tax_paid: string | null;
  self_assessment_tax_paid: string | null;
}

export interface TaxPeriodMeta {
  rule_id: string;
  rule_version: string;
  financial_year: string;
  assessment_year: string;
  legislation: string;
  status: "active" | "historical" | "requires_review" | "deprecated";
  effective_from: string;
  effective_to: string;
  professional_ca_review_completed: boolean;
  verification_notes: string;
  source_urls: string[];
}

export interface SlabLineItem {
  label: string;
  rate_pct: string;
  taxable_in_slab: string;
  tax_amount: string;
}

export interface TaxBreakdown {
  calculation_id: string;
  rule_id: string;
  rule_version: string;
  rule_status: string;
  legislation: string;
  financial_year: string;
  assessment_year: string;
  regime: TaxRegime;
  regime_label: string;
  status: "computed" | "incomplete" | "unsupported" | "requires_review";
  gross_total_income: string | null;
  standard_deduction: string;
  hra_exemption: string;
  chapter_via_deductions: string;
  taxable_income_rounded_288a: string | null;
  slab_breakdown: SlabLineItem[];
  slab_tax: string;
  rebate_87a: string;
  rebate_marginal_relief: string;
  surcharge_rate_pct: string;
  surcharge_marginal_relief: string;
  surcharge_final: string;
  health_education_cess: string;
  total_tax_liability: string;
  tds_credit: string | null;
  net_payable_or_refund: string | null;
  effective_tax_rate_pct: string;
  assumptions: string[];
  missing_fields: string[];
  unsupported_reasons: string[];
  warnings: string[];
  source_urls: string[];
}

export interface RegimeComparisonResponse {
  comparison_id: string;
  financial_year: string;
  assessment_year: string;
  rule_id: string;
  rule_version: string;
  rule_status: string;
  legislation: string;
  status: "computed" | "incomplete" | "unsupported" | "requires_review";
  new_regime: TaxBreakdown | null;
  old_regime: TaxBreakdown | null;
  recommended_regime: TaxRegime | null;
  tax_savings_inr: string | null;
  missing_fields: string[];
  unsupported_reasons: string[];
  warnings: string[];
}

export interface DeductionEligibilityItem {
  section: string;
  title: string;
  status:
    | "confirmed_eligible"
    | "potentially_eligible"
    | "missing_evidence"
    | "unsupported"
    | "ineligible"
    | "requires_professional_review";
  regime_applicability: string;
  claimed_amount: string | null;
  eligible_limit: string | null;
  allowed_estimate: string | null;
  remaining_headroom: string | null;
  legal_reference: string;
  required_evidence: string[];
  rationale: string;
}

export interface ScenarioResult {
  scenario_label: string;
  baseline_regime: TaxRegime;
  scenario_regime: TaxRegime;
  baseline_tax: string | null;
  scenario_tax: string | null;
  tax_delta: string | null;
  estimated_cash_outflow: string;
  assumptions: string[];
  warnings: string[];
  mutates_profile: boolean;
}

export interface KnowledgeHit {
  doc_id: string;
  title: string;
  issuing_authority: string;
  source_url: string;
  legislation: string;
  section_ref: string;
  tax_period: string;
  verification_status: string;
  content: string;
  score: number;
}

export interface ProfileEnvelope {
  financial_year: string;
  profile: TaxProfilePayload;
  conflicts: Array<{ field: string; values: string[]; sources: string[]; message: string }>;
  reconciliation_findings: Array<{
    id: string;
    finding_type: string;
    severity: string;
    explanation: string;
    suggested_action: string;
  }>;
  completeness: {
    required_present: string[];
    required_missing: string[];
    has_conflicts: boolean;
    ready_for_comparison: boolean;
    source_document_count: number;
  };
}

export function useTaxPeriods(enabled = true) {
  return useQuery({
    queryKey: ["financial", "periods"],
    queryFn: () =>
      api<{ default_financial_year: string; periods: TaxPeriodMeta[] }>(
        "/api/financial/tax/periods?include_unverified=true"
      ),
    enabled,
    staleTime: 60_000,
  });
}

export function useFinancialProfile(financialYear: string, enabled = true) {
  return useQuery({
    queryKey: ["financial", "profile", financialYear],
    queryFn: () =>
      api<ProfileEnvelope>(
        `/api/financial/profile?financial_year=${encodeURIComponent(financialYear)}`
      ),
    enabled,
  });
}

export function useCompareTaxMutation() {
  return useMutation({
    mutationFn: (body: {
      profile: TaxProfilePayload;
      allow_requires_review: boolean;
      persist_history?: boolean;
    }) => api<RegimeComparisonResponse>("/api/financial/tax/compare", { method: "POST", json: body }),
  });
}

export function useEligibilityMutation() {
  return useMutation({
    mutationFn: (body: {
      profile: TaxProfilePayload;
      selected_regime: TaxRegime;
      allow_requires_review: boolean;
    }) =>
      api<{ items: DeductionEligibilityItem[] }>(
        "/api/financial/tax/eligibility",
        { method: "POST", json: body }
      ),
  });
}

export function useSimulateScenarioMutation() {
  return useMutation({
    mutationFn: (body: {
      profile: TaxProfilePayload;
      baseline_regime: TaxRegime;
      allow_requires_review: boolean;
      change: {
        label: string;
        regime?: TaxRegime;
        deduction_80c_set?: string | null;
        nps_80ccd_1b_set?: string | null;
        gross_salary_delta?: string;
      };
    }) => api<ScenarioResult>("/api/financial/tax/simulate", { method: "POST", json: body }),
  });
}

export function useSearchTaxKnowledgeMutation() {
  return useMutation({
    mutationFn: (body: {
      query: string;
      financial_year?: string;
      include_unverified?: boolean;
    }) =>
      api<{
        domain: string;
        retrieval_backend: string;
        pgvector_status: string;
        hits: KnowledgeHit[];
      }>("/api/financial/tax/knowledge/search", { method: "POST", json: body }),
  });
}

export async function downloadTaxAuditPack(body: {
  profile: TaxProfilePayload;
  selected_regime: TaxRegime;
  format: "csv" | "json";
  allow_requires_review: boolean;
}): Promise<void> {
  const token = session.token;
  const res = await fetch(`${API_BASE}/api/financial/tax/audit-pack`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(`Audit pack export failed (${res.status}).`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `finmind-tax-audit-${body.profile.financial_year.replace(/\s+/g, "-").toLowerCase()}.${body.format}`;
  a.click();
  URL.revokeObjectURL(url);
}
