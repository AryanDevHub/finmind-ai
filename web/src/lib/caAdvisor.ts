import {
  loadDocumentVault,
  searchDocumentVault,
  searchTaxRules,
  type VaultScope,
} from "./docVault";
import { formatINR } from "./format";
import {
  computeTaxComparison,
  deriveTaxProfileFromSources,
  findTaxSavingGaps,
  runAuditReconciliation,
} from "./taxEngine";
import type { ChatResponse, Transaction } from "@/types";

export function isCaOrTaxQuery(message: string): boolean {
  return /\b(tax|regime|80c|80d|80ccd|nps|hra|form\s*16|ais|26as|audit|itr|tds|deduction|ca|chartered|document|vault|uploaded|pdf|save\s*tax|rebate|115bac)\b/i.test(
    message
  );
}

/**
 * Answers CA, Tax-Saving, Document, and Audit questions locally and deterministically.
 * IMPORTANT: Never fabricates SQL execution or server semantic-search tool traces.
 */
export function answerCaAdvisor(
  message: string,
  transactions: Transaction[],
  scope?: VaultScope
): ChatResponse {
  const docs = loadDocumentVault(scope);
  const docHits = searchDocumentVault(message, 3, scope);
  const ruleHits = searchTaxRules(message, 2);
  const profile = deriveTaxProfileFromSources(docs);
  const comparison = computeTaxComparison(profile);
  const gaps = findTaxSavingGaps(profile);
  const audit = runAuditReconciliation(docs, transactions);

  const q = message.toLowerCase();
  const modeNote =
    "_Local browser computation only — no database SQL query was executed and no documents were sent to an external LLM._";

  // 1. Audit & Reconciliation Focus
  if (/\b(audit|26as|ais|reconcile|mismatch|notice|itr)\b/i.test(q)) {
    const checkRows = audit.checks
      .map((c) => `| ${c.title} | **${c.status.toUpperCase()}** | ${c.detail} |`)
      .join("\n");
    const scoreText = audit.score !== null ? `${audit.score}%` : "Unknown (insufficient evidence)";

    const cite = docHits[0]
      ? `> **Local Vault Excerpt:** \`${docHits[0].chunk.docTitle} · Chunk #${docHits[0].chunk.chunkIndex}\`\n> "${docHits[0].chunk.text.slice(0, 150)}"`
      : "";

    return {
      reply: `### Audit & Compliance Readiness: ${scoreText}\n\nChecked **${docs.length} local vault document(s)** against **${transactions.length} loaded ledger record(s)**:\n\n| Check | Status | Finding |\n| :--- | :--- | :--- |\n${checkRows}\n\n${cite}\n\n${modeNote}`,
      tool_trace: [],
    };
  }

  // 2. Tax-Saving Gap / 80C / 80D / NPS Focus
  if (/\b(save|gap|80c|80d|nps|80ccd|invest|march|deduction|hra)\b/i.test(q)) {
    const gapRows = gaps
      .map((g) => {
        const usedStr = g.used !== null ? formatINR(g.used) : "Unknown";
        const remStr = g.remaining !== null ? formatINR(g.remaining) : "Unknown";
        const saveStr = g.potentialTaxSaved !== null ? formatINR(g.potentialTaxSaved) : "Unknown";
        return `| ${g.section} | ${usedStr} / ${formatINR(g.limit)} | **${remStr}** | ${saveStr} |`;
      })
      .join("\n");

    const ruleNote = ruleHits[0]
      ? `> **Reference Rule:** \`${ruleHits[0].section} · ${ruleHits[0].fy}\` — ${ruleHits[0].summary}`
      : "";

    return {
      reply: `### Tax-Saving Headroom (FY 2025-26 · Old Regime)\n\n| Section | Used / Cap | Unused Headroom | Est. Tax Saved |\n| :--- | ---: | ---: | ---: |\n${gapRows}\n\n${ruleNote}\n\n${modeNote}`,
      tool_trace: [],
    };
  }

  // 3. Document-specific lookup
  if (/\b(document|vault|uploaded|form\s*16|pdf|what.*say|read)\b/i.test(q)) {
    if (docHits.length === 0) {
      return {
        reply: `### Local Document Vault (${docs.length} indexed)\n\nNo matching excerpts found. Upload or paste text in the **AI CA & Tax** tab to index documents locally.\n\n${modeNote}`,
        tool_trace: [],
      };
    }
    const excerpts = docHits
      .map(
        (h) =>
          `- **${h.chunk.docTitle}** *(Chunk #${h.chunk.chunkIndex}, keyword match ${Math.round(h.score * 100)}%)*\n  > ${h.chunk.text.slice(0, 180)}`
      )
      .join("\n");

    return {
      reply: `### Local Document Vault Search (${docs.length} indexed)\n\n${excerpts}\n\n${modeNote}`,
      tool_trace: [],
    };
  }

  // 4. Tax Regime Comparison (honest incomplete state when grossSalary is unknown)
  if (comparison.status === "incomplete" || !comparison.newRegime || !comparison.oldRegime) {
    return {
      reply: `### Personal Tax Brief — FY 2025-26 (Incomplete)\n\nI cannot compare regimes yet because **gross salary is unknown**. Enter your figures or upload a Form 16 in the **AI CA & Tax** tab to calculate an exact deterministic comparison.\n\n${modeNote}`,
      tool_trace: [],
    };
  }

  const winner = comparison.recommended === "new" ? comparison.newRegime : comparison.oldRegime;
  const refundOrPay =
    winner.netPayableOrRefund === null
      ? "Unknown (TDS paid not provided)"
      : winner.netPayableOrRefund <= 0
      ? `Refund of **${formatINR(Math.abs(winner.netPayableOrRefund))}**`
      : `Net Payable **${formatINR(winner.netPayableOrRefund)}**`;

  return {
    reply: `### Tax Regime Comparison — FY 2025-26 (AY 2026-27)\n\n**Lower Estimated Liability:** **${winner.label}** (saves **${formatINR(comparison.savingsINR ?? 0)}**).\n\n| Metric | New Regime (115BAC) | Old Regime |\n| :--- | ---: | ---: |\n| Gross Total Income | ${formatINR(comparison.newRegime.grossTotalIncome)} | ${formatINR(comparison.oldRegime.grossTotalIncome)} |\n| Std. + Chapter VI-A Deductions | ${formatINR(comparison.newRegime.standardDeduction)} | ${formatINR(comparison.oldRegime.standardDeduction + comparison.oldRegime.chapterVIADeductions)} |\n| Taxable Income | ${formatINR(comparison.newRegime.taxableIncome)} | ${formatINR(comparison.oldRegime.taxableIncome)} |\n| **Total Tax (incl. 4% Cess)** | **${formatINR(comparison.newRegime.totalTaxLiability)}** | **${formatINR(comparison.oldRegime.totalTaxLiability)}** |\n\n- **TDS Paid:** ${refundOrPay}\n- **Audit Readiness:** ${audit.score !== null ? `**${audit.score}%**` : "Unknown"}\n\n${modeNote}`,
    tool_trace: [],
  };
}
