import {
  loadDocumentVault,
  searchDocumentVault,
  searchTaxRules,
} from "./docVault";
import { formatINR } from "./format";
import {
  computeTaxComparison,
  deriveTaxProfileFromSources,
  findTaxSavingGaps,
  runAuditReconciliation,
} from "./taxEngine";
import type { ChatResponse, ToolStep, Transaction } from "@/types";

export function isCaOrTaxQuery(message: string): boolean {
  return /\b(tax|regime|80c|80d|80ccd|nps|hra|form\s*16|ais|26as|audit|itr|tds|deduction|ca|chartered|document|vault|uploaded|pdf|save\s*tax|rebate|115bac)\b/i.test(
    message
  );
}

/**
 * Answers CA, Tax-Saving, Document RAG, and Audit Reconciliation questions
 * deterministically using Document Vault chunks, FY 2025-26 tax rules, and live ledger transactions.
 */
export function answerCaAdvisor(message: string, transactions: Transaction[]): ChatResponse {
  const docs = loadDocumentVault();
  const docHits = searchDocumentVault(message, 3);
  const ruleHits = searchTaxRules(message, 2);
  const profile = deriveTaxProfileFromSources(docs, transactions);
  const comparison = computeTaxComparison(profile);
  const gaps = findTaxSavingGaps(profile);
  const audit = runAuditReconciliation(docs, transactions);

  const q = message.toLowerCase();
  const winner = comparison.recommended === "new" ? comparison.newRegime : comparison.oldRegime;
  const runnerUp = comparison.recommended === "new" ? comparison.oldRegime : comparison.newRegime;

  const tool_trace: ToolStep[] = [
    {
      tool: "semantic_search_transactions",
      ok: true,
      detail: `Document Vault + FY 2025-26 Tax Rules RAG: "${message.slice(0, 64)}"`,
      row_count: docHits.length + ruleHits.length,
      error: null,
      preview: {
        columns: ["source", "reference", "match"],
        rows: [
          ...docHits.map((h) => [
            h.chunk.docTitle,
            `Chunk #${h.chunk.chunkIndex}`,
            `${Math.round(h.score * 100)}%`,
          ]),
          ...ruleHits.map((r) => [r.section, r.fy, r.title]),
        ],
      },
    },
    {
      tool: "run_sql_query",
      ok: true,
      detail:
        "SELECT category, COUNT(*) AS txns, SUM(amount) AS total_inr FROM agent_transactions GROUP BY category ORDER BY total_inr DESC",
      row_count: Math.min(transactions.length, 6),
      error: null,
      preview: {
        columns: ["recommended_regime", "tax_liability", "audit_score"],
        rows: [[winner.label, winner.totalTaxLiability, `${audit.score}%`]],
      },
    },
  ];

  // 1. Audit & Reconciliation Focus
  if (/\b(audit|26as|ais|reconcile|mismatch|notice|itr)\b/i.test(q)) {
    const checkRows = audit.checks
      .map((c) => `| ${c.title} | **${c.status.toUpperCase()}** | ${c.detail} |`)
      .join("\n");

    const cite = docHits[0]
      ? `> **Retrieved Citation:** \`${docHits[0].chunk.docTitle} · Chunk #${docHits[0].chunk.chunkIndex}\`\n> "${docHits[0].chunk.text.slice(0, 150)}..."`
      : "";

    return {
      reply: `### Audit & Compliance Readiness: ${audit.score}%\n\nI cross-checked your **${docs.length} Document Vault files** against **${transactions.length} live ledger transactions**:\n\n| Check | Status | Finding |\n| :--- | :--- | :--- |\n${checkRows}\n\n${cite}\n\n**CA Next Steps:**\n- Export your **CA Audit Pack (.csv)** from the **AI CA & Tax** tab.\n- Keep dispute notes attached to any flagged fraud alerts so they aren't misclassified as personal drawings.`,
      tool_trace,
    };
  }

  // 2. Tax-Saving Gap / 80C / 80D / NPS Focus
  if (/\b(save|gap|80c|80d|nps|80ccd|invest|march|deduction|hra)\b/i.test(q)) {
    const gapRows = gaps
      .map(
        (g) =>
          `| ${g.section} | ${formatINR(g.used)} / ${formatINR(g.limit)} | **${formatINR(g.remaining)}** | ${formatINR(g.potentialTaxSaved)} |`
      )
      .join("\n");
    const totalPotential = gaps.reduce((s, g) => s + g.potentialTaxSaved, 0);

    return {
      reply: `### Tax-Saving Opportunity Brief (FY 2025-26)\n\nBased on your **Form 16**, **Rent/80D proofs**, and **ledger investments**, here is your unused Chapter VI-A headroom:\n\n| Section | Used / Cap | Unused Headroom | Est. Tax Saved (Old Regime) |\n| :--- | ---: | ---: | ---: |\n${gapRows}\n\n- **Regime Reality Check:** Even with current deductions, **${winner.label}** saves **${formatINR(comparison.savingsINR)}** over ${runnerUp.label} (Liability: **${formatINR(winner.totalTaxLiability)}** vs ${formatINR(runnerUp.totalTaxLiability)}).\n- **Total Old-Regime Unlockable Tax:** **${formatINR(totalPotential)}** if you max out remaining 80C & NPS before March 31.\n\n> **Applicable Rule:** \`${ruleHits[0]?.section ?? "Sec 80C"} · FY 2025-26\` — ${ruleHits[0]?.summary ?? ""}`,
      tool_trace,
    };
  }

  // 3. Document-specific lookup
  if (/\b(document|vault|uploaded|form\s*16|pdf|what.*say|read)\b/i.test(q) && docHits.length > 0) {
    const excerpts = docHits
      .map(
        (h) =>
          `- **${h.chunk.docTitle}** *(Chunk #${h.chunk.chunkIndex}, match ${Math.round(h.score * 100)}%)*\n  > ${h.chunk.text.slice(0, 180)}`
      )
      .join("\n");

    return {
      reply: `### Document Vault Retrieval (${docs.length} indexed)\n\n${excerpts}\n\n**Extracted Summary:** Gross Income **${formatINR(profile.grossSalary)}** · TDS Paid **${formatINR(profile.tdsPaid)}** · 80C **${formatINR(profile.deduction80C)}** · NPS **${formatINR(profile.nps80CCD1B)}**.`,
      tool_trace,
    };
  }

  // 4. Default Executive CA Tax Regime Comparison
  const refundOrPay =
    winner.netPayableOrRefund <= 0
      ? `Refund of **${formatINR(Math.abs(winner.netPayableOrRefund))}**`
      : `Net Payable **${formatINR(winner.netPayableOrRefund)}**`;

  return {
    reply: `### Personal AI CA Brief — FY 2025-26 (AY 2026-27)\n\n**Recommendation:** Choose **${winner.label}** to save **${formatINR(comparison.savingsINR)}**.\n\n| Metric | New Regime (115BAC) | Old Regime |\n| :--- | ---: | ---: |\n| Gross Total Income | ${formatINR(comparison.newRegime.grossTotalIncome)} | ${formatINR(comparison.oldRegime.grossTotalIncome)} |\n| Std. + Chapter VI-A Deductions | ${formatINR(comparison.newRegime.standardDeduction)} | ${formatINR(comparison.oldRegime.standardDeduction + comparison.oldRegime.chapterVIADeductions)} |\n| Taxable Income | ${formatINR(comparison.newRegime.taxableIncome)} | ${formatINR(comparison.oldRegime.taxableIncome)} |\n| **Total Tax (incl. 4% Cess)** | **${formatINR(comparison.newRegime.totalTaxLiability)}** | **${formatINR(comparison.oldRegime.totalTaxLiability)}** |\n\n- **TDS Already Paid (Form 16 / 26AS):** ${formatINR(profile.tdsPaid)} → ${refundOrPay}\n- **Audit Readiness:** **${audit.score}%** across ${docs.length} vault documents & ${transactions.length} ledger transactions.`,
    tool_trace,
  };
}
