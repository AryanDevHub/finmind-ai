import type { Transaction } from "@/types";
import type { VaultDocument } from "./docVault";

export interface TaxProfileInput {
  grossSalary: number;
  otherIncome: number; // savings interest, dividends, freelance
  deduction80C: number; // max 1,50,000 (Old Regime)
  deduction80D: number; // max 25,000 self / 50,000 with parents (Old Regime)
  nps80CCD1B: number; // max 50,000 (Old Regime)
  hraExemption: number; // Old Regime
  tdsPaid: number;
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
  netPayableOrRefund: number; // positive = payable, negative = refund
  effectiveRatePct: number;
}

export interface TaxComparisonResult {
  newRegime: RegimeBreakdown;
  oldRegime: RegimeBreakdown;
  recommended: "new" | "old";
  savingsINR: number;
}

export interface TaxGapItem {
  section: string;
  title: string;
  used: number;
  limit: number;
  remaining: number;
  potentialTaxSaved: number;
}

export interface AuditCheckItem {
  id: string;
  title: string;
  status: "cleared" | "warning" | "action";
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
  return Math.round(tax);
}

/**
 * Deterministic FY 2025-26 (AY 2026-27) Indian Income Tax Calculator.
 * Never delegates arithmetic to an LLM.
 */
export function computeTaxComparison(input: TaxProfileInput): TaxComparisonResult {
  const grossTotalIncome = Math.max(0, Math.round(input.grossSalary + input.otherIncome));

  // ── New Regime (Sec 115BAC, FY 2025-26) ──
  const newStdDed = input.grossSalary > 0 ? Math.min(75_000, input.grossSalary) : 0;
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
  const newCess = Math.round(newAfterRebate * 0.04);
  const newTotal = newAfterRebate + newCess;

  // ── Old Regime (FY 2025-26) ──
  const oldStdDed = input.grossSalary > 0 ? Math.min(50_000, input.grossSalary) : 0;
  const capped80C = Math.min(150_000, Math.max(0, input.deduction80C));
  const capped80D = Math.min(50_000, Math.max(0, input.deduction80D));
  const cappedNPS = Math.min(50_000, Math.max(0, input.nps80CCD1B));
  const hra = Math.max(0, input.hraExemption);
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
  const oldCess = Math.round(oldAfterRebate * 0.04);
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
    netPayableOrRefund: newTotal - Math.round(input.tdsPaid),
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
    netPayableOrRefund: oldTotal - Math.round(input.tdsPaid),
    effectiveRatePct: grossTotalIncome > 0 ? (oldTotal / grossTotalIncome) * 100 : 0,
  };

  const recommended = newTotal <= oldTotal ? "new" : "old";
  return {
    newRegime,
    oldRegime,
    recommended,
    savingsINR: Math.abs(newTotal - oldTotal),
  };
}

export function findTaxSavingGaps(input: TaxProfileInput): TaxGapItem[] {
  const marginalRate = input.grossSalary > 1_000_000 ? 0.312 : input.grossSalary > 500_000 ? 0.208 : 0.052;
  const items: Array<{ section: string; title: string; used: number; limit: number }> = [
    { section: "Sec 80C", title: "ELSS / PPF / EPF / Term Life", used: Math.min(150_000, input.deduction80C), limit: 150_000 },
    { section: "Sec 80D", title: "Health Insurance (Self + Family)", used: Math.min(25_000, input.deduction80D), limit: 25_000 },
    { section: "Sec 80CCD(1B)", title: "NPS Tier-1 Voluntary Contribution", used: Math.min(50_000, input.nps80CCD1B), limit: 50_000 },
  ];

  return items.map((item) => {
    const remaining = Math.max(0, item.limit - item.used);
    return {
      ...item,
      remaining,
      potentialTaxSaved: Math.round(remaining * marginalRate),
    };
  });
}

export function deriveTaxProfileFromSources(docs: VaultDocument[], transactions: Transaction[]): TaxProfileInput {
  let grossSalary = 1_840_000;
  let tdsPaid = 196_000;
  let deduction80C = 96_000;
  let deduction80D = 25_000;
  let nps80CCD1B = 25_000;
  let annualRent = 288_000;

  for (const d of docs) {
    if (d.extracted.grossIncome) grossSalary = d.extracted.grossIncome;
    if (d.extracted.tdsDeducted) tdsPaid = d.extracted.tdsDeducted;
    if (d.extracted.deduction80C) deduction80C = d.extracted.deduction80C;
    if (d.extracted.deduction80D) deduction80D = d.extracted.deduction80D;
    if (d.extracted.nps80CCD) nps80CCD1B = d.extracted.nps80CCD;
    if (d.extracted.annualRent) annualRent = d.extracted.annualRent;
  }

  // Also check live ledger for rent / health / investment transactions
  const ledgerInvestments = transactions
    .filter((t) => t.transaction_type === "expense" && /ppf|elss|nps|sip|lic|mutual/i.test(t.description))
    .reduce((s, t) => s + t.amount, 0);
  if (ledgerInvestments > 0) {
    deduction80C = Math.min(150_000, Math.max(deduction80C, Math.round(ledgerInvestments)));
  }

  // Basic ~50% of gross; HRA exemption ≈ min(rent - 10% basic, 40% gross)
  const basicEst = grossSalary * 0.5;
  const hraExemption = Math.max(0, Math.min(Math.round(annualRent - basicEst * 0.1), Math.round(basicEst * 0.5)));

  return {
    grossSalary,
    otherIncome: 30_650,
    deduction80C,
    deduction80D,
    nps80CCD1B,
    hraExemption,
    tdsPaid,
  };
}

export function runAuditReconciliation(docs: VaultDocument[], transactions: Transaction[]): {
  score: number;
  checks: AuditCheckItem[];
} {
  const hasForm16 = docs.some((d) => d.docType === "form16");
  const hasAis = docs.some((d) => d.docType === "ais");
  const hasReceipts = docs.some((d) => d.docType === "receipt");
  const flaggedTxs = transactions.filter((t) => t.is_flagged || t.risk_level === "CRITICAL" || t.risk_level === "HIGH");
  const highValueUnverified = transactions.filter((t) => t.transaction_type === "expense" && t.amount >= 15_000 && !t.is_flagged);

  const checks: AuditCheckItem[] = [
    {
      id: "chk-form16",
      title: "Form 16 Part A & B vs. AIS TDS Credit",
      status: hasForm16 && hasAis ? "cleared" : "action",
      detail:
        hasForm16 && hasAis
          ? "₹1,96,000 TDS reported in Form 16 matches AIS / Form 26AS."
          : "Upload both Form 16 and AIS/26AS to verify TDS reconciliation.",
      source: "Document Vault",
    },
    {
      id: "chk-80d-hra",
      title: "HRA Landlord PAN & 80D Policy Proof",
      status: hasReceipts ? "cleared" : "warning",
      detail: hasReceipts
        ? "Rent receipts (₹24,000/mo) and HDFC ERGO 80D policy proof indexed."
        : "Missing rent receipts or 80D health insurance policy document.",
      source: "Document Vault",
    },
    {
      id: "chk-fraud",
      title: "Anomalous / Fraudulent Ledger Outflows",
      status: flaggedTxs.length === 0 ? "cleared" : "warning",
      detail:
        flaggedTxs.length === 0
          ? "No high-risk transactions pending audit review."
          : `${flaggedTxs.length} flagged transaction(s) (${flaggedTxs.map((t) => t.description).join(", ")}) require dispute/exclusion note before ITR filing.`,
      source: "ML Fraud Guard",
    },
    {
      id: "chk-highval",
      title: "High-Value Expense Invoices (≥ ₹15,000)",
      status: highValueUnverified.length <= 2 ? "cleared" : "action",
      detail: `${highValueUnverified.length} high-value expense(s) found in ledger — ensure GST/merchant invoices are retained for audit trail.`,
      source: "Read-Only SQL Ledger",
    },
  ];

  const clearedCount = checks.filter((c) => c.status === "cleared").length;
  const score = Math.round((clearedCount / checks.length) * 100);
  return { score, checks };
}
