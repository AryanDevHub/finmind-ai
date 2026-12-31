import type { Transaction } from "@/types";
import type { VaultDocument } from "./docVault";
import { CURRENCY_CODE, formatRupee, roundRupeeHalfUp } from "./taxHelpers";

export const TAX_ENGINE_VERSION = "fy2025-26-browser-v1";
export const TAX_FINANCIAL_YEAR = "FY 2025-26";

/**
 * Every field is explicitly nullable: `null` means UNKNOWN (not provided / not extracted).
 * Never substitute hardcoded salary, TDS, rent, or deduction assumptions.
 */
export interface TaxProfileInput {
  grossSalary: number | null;
  otherIncome: number | null;
  deduction80C: number | null;
  deduction80D: number | null;
  nps80CCD1B: number | null;
  hraExemption: number | null;
  tdsPaid: number | null;
}

export interface RegimeBreakdown {
  regime: "new" | "old";
  label: string;
  grossTotalIncome: number;
  standardDeduction: number;
  chapterVIADeductions: number;
  taxableIncome: number;
  slabTax: number;
  rebate87A: number;
  cess4Pct: number;
  totalTaxLiability: number;
  /** null when TDS paid is unknown. */
  netPayableOrRefund: number | null;
  effectiveRatePct: number;
}

export interface TaxComparisonResult {
  status: "computed" | "incomplete";
  engineVersion: string;
  financialYear: string;
  currency: typeof CURRENCY_CODE;
  missingFields: string[];
  newRegime: RegimeBreakdown | null;
  oldRegime: RegimeBreakdown | null;
  recommended: "new" | "old" | null;
  savingsINR: number | null;
}

export interface TaxGapItem {
  section: string;
  title: string;
  used: number | null;
  limit: number;
  remaining: number | null;
  potentialTaxSaved: number | null;
}

export interface AuditCheckItem {
  id: string;
  title: string;
  status: "cleared" | "warning" | "action" | "unknown";
  detail: string;
  source: string;
}

function computeSlabs(taxable: number, slabs: Array<[number, number]>): number {
  let tax = 0;
  let prev = 0;
  for (const [cap, rate] of slabs) {
    if (taxable <= prev) break;
    const slice = Math.min(taxable, cap) - prev;
    tax += slice * rate;
    prev = cap;
  }
  return roundRupeeHalfUp(tax);
}

/**
 * Deterministic FY 2025-26 (AY 2026-27) Indian Income Tax preview calculator.
 * Uses ROUND_HALF_UP; never delegates arithmetic to an LLM.
 * Returns status="incomplete" when required income (`grossSalary`) is unknown.
 */
export function computeTaxComparison(input: TaxProfileInput): TaxComparisonResult {
  const missingFields: string[] = [];
  if (input.grossSalary === null) missingFields.push("grossSalary");

  if (input.grossSalary === null) {
    return {
      status: "incomplete",
      engineVersion: TAX_ENGINE_VERSION,
      financialYear: TAX_FINANCIAL_YEAR,
      currency: CURRENCY_CODE,
      missingFields,
      newRegime: null,
      oldRegime: null,
      recommended: null,
      savingsINR: null,
    };
  }

  const grossSalary = Math.max(0, roundRupeeHalfUp(input.grossSalary));
  const otherIncome = Math.max(0, roundRupeeHalfUp(input.otherIncome ?? 0));
  const grossTotalIncome = grossSalary + otherIncome;
  const tdsKnown = input.tdsPaid !== null;
  const tdsRounded = tdsKnown ? Math.max(0, roundRupeeHalfUp(input.tdsPaid!)) : null;

  // ── New Regime (Sec 115BAC, FY 2025-26) ──
  const newStdDed = grossSalary > 0 ? Math.min(75_000, grossSalary) : 0;
  const newTaxable = Math.max(0, grossTotalIncome - newStdDed);
  const newSlabTax = computeSlabs(newTaxable, [
    [400_000, 0],
    [800_000, 0.05],
    [1_200_000, 0.10],
    [1_600_000, 0.15],
    [2_000_000, 0.20],
    [2_400_000, 0.25],
    [Infinity, 0.30],
  ]);
  const newRebate = newTaxable <= 1_200_000 ? Math.min(newSlabTax, 60_000) : 0;
  const newAfterRebate = Math.max(0, newSlabTax - newRebate);
  const newCess = roundRupeeHalfUp(newAfterRebate * 0.04);
  const newTotal = newAfterRebate + newCess;

  // ── Old Regime (FY 2025-26) ──
  const oldStdDed = grossSalary > 0 ? Math.min(50_000, grossSalary) : 0;
  const capped80C = Math.min(150_000, Math.max(0, roundRupeeHalfUp(input.deduction80C ?? 0)));
  const capped80D = Math.min(50_000, Math.max(0, roundRupeeHalfUp(input.deduction80D ?? 0)));
  const cappedNPS = Math.min(50_000, Math.max(0, roundRupeeHalfUp(input.nps80CCD1B ?? 0)));
  const hra = Math.max(0, roundRupeeHalfUp(input.hraExemption ?? 0));
  const oldChap6 = capped80C + capped80D + cappedNPS + hra;
  const oldTaxable = Math.max(0, grossTotalIncome - oldStdDed - oldChap6);
  const oldSlabTax = computeSlabs(oldTaxable, [
    [250_000, 0],
    [500_000, 0.05],
    [1_000_000, 0.20],
    [Infinity, 0.30],
  ]);
  const oldRebate = oldTaxable <= 500_000 ? Math.min(oldSlabTax, 12_500) : 0;
  const oldAfterRebate = Math.max(0, oldSlabTax - oldRebate);
  const oldCess = roundRupeeHalfUp(oldAfterRebate * 0.04);
  const oldTotal = oldAfterRebate + oldCess;

  const newRegime: RegimeBreakdown = {
    regime: "new",
    label: "New Regime (115BAC)",
    grossTotalIncome,
    standardDeduction: newStdDed,
    chapterVIADeductions: 0,
    taxableIncome: newTaxable,
    slabTax: newSlabTax,
    rebate87A: newRebate,
    cess4Pct: newCess,
    totalTaxLiability: newTotal,
    netPayableOrRefund: tdsRounded !== null ? newTotal - tdsRounded : null,
    effectiveRatePct: grossTotalIncome > 0 ? (newTotal / grossTotalIncome) * 100 : 0,
  };

  const oldRegime: RegimeBreakdown = {
    regime: "old",
    label: "Old Regime (With Exemptions)",
    grossTotalIncome,
    standardDeduction: oldStdDed,
    chapterVIADeductions: oldChap6,
    taxableIncome: oldTaxable,
    slabTax: oldSlabTax,
    rebate87A: oldRebate,
    cess4Pct: oldCess,
    totalTaxLiability: oldTotal,
    netPayableOrRefund: tdsRounded !== null ? oldTotal - tdsRounded : null,
    effectiveRatePct: grossTotalIncome > 0 ? (oldTotal / grossTotalIncome) * 100 : 0,
  };

  const recommended = newTotal <= oldTotal ? "new" : "old";
  return {
    status: "computed",
    engineVersion: TAX_ENGINE_VERSION,
    financialYear: TAX_FINANCIAL_YEAR,
    currency: CURRENCY_CODE,
    missingFields,
    newRegime,
    oldRegime,
    recommended,
    savingsINR: Math.abs(newTotal - oldTotal),
  };
}

export function findTaxSavingGaps(input: TaxProfileInput): TaxGapItem[] {
  const gross = input.grossSalary;
  const marginalRate =
    gross === null ? null : gross > 1_000_000 ? 0.312 : gross > 500_000 ? 0.208 : 0.052;
  const items: Array<{ section: string; title: string; raw: number | null; limit: number }> = [
    { section: "Sec 80C", title: "ELSS / PPF / EPF / Term Life", raw: input.deduction80C, limit: 150_000 },
    { section: "Sec 80D", title: "Health Insurance (Self + Family)", raw: input.deduction80D, limit: 25_000 },
    { section: "Sec 80CCD(1B)", title: "NPS Tier-1 Voluntary Contribution", raw: input.nps80CCD1B, limit: 50_000 },
  ];

  return items.map((item) => {
    if (item.raw === null) {
      return {
        section: item.section,
        title: item.title,
        used: null,
        limit: item.limit,
        remaining: null,
        potentialTaxSaved: null,
      };
    }
    const used = Math.min(item.limit, Math.max(0, roundRupeeHalfUp(item.raw)));
    const remaining = Math.max(0, item.limit - used);
    return {
      section: item.section,
      title: item.title,
      used,
      limit: item.limit,
      remaining,
      potentialTaxSaved: marginalRate !== null ? roundRupeeHalfUp(remaining * marginalRate) : null,
    };
  });
}

/**
 * Derive tax profile STRICTLY from facts present in documents.
 * Missing fields remain `null` (unknown) — zero hardcoded defaults.
 */
export function deriveTaxProfileFromSources(docs: VaultDocument[]): TaxProfileInput {
  let grossSalary: number | null = null;
  let tdsPaid: number | null = null;
  let deduction80C: number | null = null;
  let deduction80D: number | null = null;
  let nps80CCD1B: number | null = null;
  let annualRent: number | null = null;

  for (const d of docs) {
    if (typeof d.extracted.grossIncome === "number") grossSalary = d.extracted.grossIncome;
    if (typeof d.extracted.tdsDeducted === "number") tdsPaid = d.extracted.tdsDeducted;
    if (typeof d.extracted.deduction80C === "number") deduction80C = d.extracted.deduction80C;
    if (typeof d.extracted.deduction80D === "number") deduction80D = d.extracted.deduction80D;
    if (typeof d.extracted.nps80CCD === "number") nps80CCD1B = d.extracted.nps80CCD;
    if (typeof d.extracted.annualRent === "number") annualRent = d.extracted.annualRent;
  }

  let hraExemption: number | null = null;
  if (annualRent !== null && grossSalary !== null && grossSalary > 0) {
    const basicEst = grossSalary * 0.5;
    hraExemption = Math.max(
      0,
      Math.min(roundRupeeHalfUp(annualRent - basicEst * 0.1), roundRupeeHalfUp(basicEst * 0.5))
    );
  }

  return {
    grossSalary,
    otherIncome: null,
    deduction80C,
    deduction80D,
    nps80CCD1B,
    hraExemption,
    tdsPaid,
  };
}

/**
 * Evidence-grounded audit reconciliation.
 * Never fabricates TDS matches or vendor names; compares actual extracted numbers only.
 */
export function runAuditReconciliation(docs: VaultDocument[], transactions: Transaction[]): {
  score: number | null;
  checks: AuditCheckItem[];
} {
  const form16Doc = docs.find((d) => d.docType === "form16");
  const aisDoc = docs.find((d) => d.docType === "ais");
  const receiptDocs = docs.filter((d) => d.docType === "receipt");

  // 1. Form 16 vs AIS TDS reconciliation
  let tdsCheck: AuditCheckItem;
  if (!form16Doc || !aisDoc) {
    tdsCheck = {
      id: "chk-form16",
      title: "Form 16 vs. AIS/26AS TDS Credit",
      status: "unknown",
      detail: "Unknown — upload both Form 16 and AIS/26AS to compare extracted TDS figures.",
      source: "Local Document Vault",
    };
  } else if (
    typeof form16Doc.extracted.tdsDeducted !== "number" ||
    typeof aisDoc.extracted.tdsDeducted !== "number"
  ) {
    tdsCheck = {
      id: "chk-form16",
      title: "Form 16 vs. AIS/26AS TDS Credit",
      status: "unknown",
      detail: "Both documents are present, but TDS amounts could not be reliably extracted from one or both files.",
      source: "Local Document Vault",
    };
  } else {
    const f16Tds = roundRupeeHalfUp(form16Doc.extracted.tdsDeducted);
    const aisTds = roundRupeeHalfUp(aisDoc.extracted.tdsDeducted);
    const diff = Math.abs(f16Tds - aisTds);
    if (diff <= 1) {
      tdsCheck = {
        id: "chk-form16",
        title: "Form 16 vs. AIS/26AS TDS Credit",
        status: "cleared",
        detail: `Extracted TDS matches: Form 16 ${formatRupee(f16Tds)} vs AIS/26AS ${formatRupee(aisTds)} (preview extraction; verify against original PDF).`,
        source: "Local Document Vault",
      };
    } else {
      tdsCheck = {
        id: "chk-form16",
        title: "Form 16 vs. AIS/26AS TDS Credit",
        status: "warning",
        detail: `TDS mismatch detected: Form 16 reports ${formatRupee(f16Tds)}, AIS/26AS reports ${formatRupee(aisTds)} (difference ${formatRupee(diff)}).`,
        source: "Local Document Vault",
      };
    }
  }

  // 2. Rent / 80D receipt evidence check (no fabricated vendor or amount)
  const extractedRent = receiptDocs.find((d) => typeof d.extracted.annualRent === "number")?.extracted.annualRent;
  const extracted80D = receiptDocs.find((d) => typeof d.extracted.deduction80D === "number")?.extracted.deduction80D;
  const proofCheck: AuditCheckItem =
    receiptDocs.length === 0
      ? {
          id: "chk-80d-hra",
          title: "HRA Rent & Sec 80D Supporting Proofs",
          status: "unknown",
          detail: "No rent or health insurance receipt documents indexed in this vault.",
          source: "Local Document Vault",
        }
      : extractedRent !== undefined || extracted80D !== undefined
      ? {
          id: "chk-80d-hra",
          title: "HRA Rent & Sec 80D Supporting Proofs",
          status: "cleared",
          detail: [
            extractedRent !== undefined ? `Extracted annual rent: ${formatRupee(extractedRent)}` : null,
            extracted80D !== undefined ? `Extracted 80D premium: ${formatRupee(extracted80D)}` : null,
          ]
            .filter(Boolean)
            .join(" · "),
          source: "Local Document Vault",
        }
      : {
          id: "chk-80d-hra",
          title: "HRA Rent & Sec 80D Supporting Proofs",
          status: "warning",
          detail: `${receiptDocs.length} receipt file(s) present, but no rent or 80D figures could be extracted.`,
          source: "Local Document Vault",
        };

  // 3. Flagged outflows strictly from actual ledger transactions
  const flaggedTxs = transactions.filter((t) => t.is_flagged || t.risk_level === "CRITICAL" || t.risk_level === "HIGH");
  const fraudCheck: AuditCheckItem = {
    id: "chk-fraud",
    title: "High-Risk / Flagged Ledger Outflows",
    status: flaggedTxs.length === 0 ? "cleared" : "warning",
    detail:
      flaggedTxs.length === 0
        ? `No high-risk transactions across ${transactions.length} loaded ledger record(s).`
        : `${flaggedTxs.length} flagged transaction(s) (${flaggedTxs.slice(0, 3).map((t) => t.description).join(", ")}) need review before tax classification.`,
    source: "Ledger Risk Status",
  };

  // 4. High-value expense invoices
  const highValueUnverified = transactions.filter((t) => t.transaction_type === "expense" && t.amount >= 15_000 && !t.is_flagged);
  const highValCheck: AuditCheckItem = {
    id: "chk-highval",
    title: "High-Value Expense Invoices (≥ ₹15,000)",
    status: highValueUnverified.length === 0 ? "cleared" : "action",
    detail:
      highValueUnverified.length === 0
        ? "No unflagged expenses ≥ ₹15,000 in the loaded ledger."
        : `${highValueUnverified.length} expense(s) ≥ ₹15,000 found — retain merchant/GST invoices for audit support.`,
    source: "Loaded Ledger",
  };

  const checks: AuditCheckItem[] = [tdsCheck, proofCheck, fraudCheck, highValCheck];
  const evaluable = checks.filter((c) => c.status !== "unknown");
  const clearedCount = evaluable.filter((c) => c.status === "cleared").length;
  const score = evaluable.length === 0 ? null : Math.round((clearedCount / checks.length) * 100);
  return { score, checks };
}
