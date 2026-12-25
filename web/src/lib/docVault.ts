export interface VaultDocChunk {
  id: string;
  docId: string;
  docTitle: string;
  docType: "form16" | "ais" | "receipt" | "invoice" | "statement" | "other";
  chunkIndex: number;
  text: string;
}

export interface VaultDocument {
  id: string;
  title: string;
  docType: VaultDocChunk["docType"];
  sizeBytes: number;
  uploadedAt: string;
  chunks: VaultDocChunk[];
  extracted: {
    grossIncome?: number;
    tdsDeducted?: number;
    deduction80C?: number;
    deduction80D?: number;
    nps80CCD?: number;
    annualRent?: number;
  };
}

export interface TaxRule {
  id: string;
  section: string;
  fy: string;
  title: string;
  summary: string;
  keywords: string[];
}

export const TAX_RULES_FY25_26: readonly TaxRule[] = [
  {
    id: "rule-new-slabs",
    section: "Sec 115BAC (New Regime)",
    fy: "FY 2025-26",
    title: "New Tax Regime Slabs & ₹75,000 Standard Deduction",
    summary:
      "Slabs: 0–4L (0%), 4–8L (5%), 8–12L (10%), 12–16L (15%), 16–20L (20%), 20–24L (25%), >24L (30%). Salaried taxpayers get ₹75,000 Standard Deduction and Sec 87A rebate up to ₹12,00,000 taxable income.",
    keywords: ["new regime", "slab", "115bac", "standard deduction", "87a", "rebate", "tax"],
  },
  {
    id: "rule-old-slabs",
    section: "Old Tax Regime",
    fy: "FY 2025-26",
    title: "Old Regime Slabs & Chapter VI-A Deductions",
    summary:
      "Slabs: 0–2.5L (0%), 2.5–5L (5%), 5–10L (20%), >10L (30%) plus ₹50,000 Standard Deduction. Allows HRA, Sec 80C (₹1.5L), Sec 80D (₹25k/₹50k), and Sec 80CCD(1B) NPS (₹50k).",
    keywords: ["old regime", "slab", "chapter vi-a", "deduction", "exemption", "tax"],
  },
  {
    id: "rule-80c",
    section: "Sec 80C",
    fy: "FY 2025-26",
    title: "ELSS, PPF, EPF, Term Life & Home Loan Principal",
    summary:
      "Deduction up to ₹1,50,000/year under the Old Regime for EPF, PPF, ELSS mutual funds, 5-year tax-saver FDs, life insurance premiums, and children's tuition fees.",
    keywords: ["80c", "elss", "ppf", "epf", "lic", "tax saving", "investment", "1.5l"],
  },
  {
    id: "rule-80d",
    section: "Sec 80D",
    fy: "FY 2025-26",
    title: "Health Insurance & Preventive Checkup",
    summary:
      "Up to ₹25,000 for self/spouse/children (₹50,000 if senior citizen) plus an additional ₹25,000 (or ₹50,000 for senior parents). Includes ₹5,000 preventive health checkup sub-limit.",
    keywords: ["80d", "health", "insurance", "mediclaim", "medical", "parents"],
  },
  {
    id: "rule-80ccd1b",
    section: "Sec 80CCD(1B)",
    fy: "FY 2025-26",
    title: "Additional NPS Tier-1 Deduction",
    summary:
      "Exclusive ₹50,000 deduction under Old Regime over and above the ₹1,50,000 Sec 80C limit for voluntary National Pension System (NPS Tier-1) contributions.",
    keywords: ["80ccd", "nps", "pension", "retirement", "50000"],
  },
  {
    id: "rule-hra",
    section: "Sec 10(13A)",
    fy: "FY 2025-26",
    title: "House Rent Allowance (HRA) Exemption",
    summary:
      "Old Regime exemption is the minimum of: (1) Actual HRA received, (2) 50% of basic salary in metro cities (40% non-metro), or (3) Rent paid minus 10% of basic salary. PAN of landlord required if annual rent > ₹1,00,000.",
    keywords: ["hra", "rent", "landlord", "10(13a)", "house rent"],
  },
  {
    id: "rule-audit-ais",
    section: "AIS / Form 26AS",
    fy: "FY 2025-26",
    title: "TDS & Interest Income Reconciliation",
    summary:
      "All Form 16 TDS, bank savings interest (Sec 80TTA up to ₹10,000 in Old Regime), dividends, and high-value transactions in AIS must match your ITR and bank ledger to avoid Sec 143(1) mismatch notices.",
    keywords: ["ais", "26as", "tds", "audit", "mismatch", "143(1)", "itr", "reconcile", "interest"],
  },
];

const STORAGE_KEY = "finmind_doc_vault_v1";

function chunkText(docId: string, docTitle: string, docType: VaultDocChunk["docType"], raw: string): VaultDocChunk[] {
  const normalized = raw.replace(/\r\n/g, "\n").trim();
  if (!normalized) return [];
  const paragraphs = normalized
    .split(/\n{2,}/)
    .map((p) => p.trim())
    .filter(Boolean);

  const chunks: VaultDocChunk[] = [];
  let buffer = "";
  let idx = 0;

  for (const para of paragraphs) {
    if (buffer.length + para.length > 480 && buffer.length > 0) {
      chunks.push({
        id: `${docId}-c${idx}`,
        docId,
        docTitle,
        docType,
        chunkIndex: idx + 1,
        text: buffer.trim(),
      });
      idx++;
      buffer = para;
    } else {
      buffer = buffer ? `${buffer}\n${para}` : para;
    }
  }
  if (buffer.trim()) {
    chunks.push({
      id: `${docId}-c${idx}`,
      docId,
      docTitle,
      docType,
      chunkIndex: idx + 1,
      text: buffer.trim(),
    });
  }
  return chunks;
}

function parseINRFromText(text: string, patterns: RegExp[]): number | undefined {
  for (const re of patterns) {
    const m = text.match(re);
    if (m?.[1]) {
      const val = Number(m[1].replace(/,/g, ""));
      if (Number.isFinite(val) && val > 0) return val;
    }
  }
  return undefined;
}

export function extractFinancialSignals(text: string): VaultDocument["extracted"] {
  return {
    grossIncome: parseINRFromText(text, [
      /(?:gross\s*(?:salary|income|total)|total\s*ctc|annual\s*salary)\D{0,20}₹?\s*([\d,]{5,})/i,
    ]),
    tdsDeducted: parseINRFromText(text, [/(?:tds\s*deducted|total\s*tax\s*deducted)\D{0,20}₹?\s*([\d,]{4,})/i]),
    deduction80C: parseINRFromText(text, [/(?:80c|epf|elss|ppf)\D{0,25}₹?\s*([\d,]{4,})/i]),
    deduction80D: parseINRFromText(text, [/(?:80d|health\s*insurance|mediclaim)\D{0,25}₹?\s*([\d,]{4,})/i]),
    nps80CCD: parseINRFromText(text, [/(?:80ccd|nps)\D{0,25}₹?\s*([\d,]{4,})/i]),
    annualRent: parseINRFromText(text, [/(?:annual\s*rent|total\s*rent\s*paid)\D{0,20}₹?\s*([\d,]{5,})/i]),
  };
}

export function inferDocType(filename: string, text: string): VaultDocChunk["docType"] {
  const s = `${filename} ${text.slice(0, 400)}`.toLowerCase();
  if (s.includes("form 16") || s.includes("form16")) return "form16";
  if (s.includes("26as") || s.includes("ais") || s.includes("annual information")) return "ais";
  if (s.includes("invoice") || s.includes("gst")) return "invoice";
  if (s.includes("receipt") || s.includes("80d") || s.includes("rent") || s.includes("80c")) return "receipt";
  if (s.includes("statement") || s.includes("hdfc") || s.includes("icici")) return "statement";
  return "other";
}

function makeSampleDocs(): VaultDocument[] {
  const samples: Array<{ id: string; title: string; docType: VaultDocChunk["docType"]; text: string }> = [
    {
      id: "doc-form16-2526",
      title: "Form 16 — Part A & B (FY 2025-26).pdf",
      docType: "form16",
      text: `Employer: FinTech Systems India Pvt Ltd | Assessment Year: 2026-27 (FY 2025-26)
Gross Salary (Sec 17(1)): ₹18,40,000 | Basic Salary: ₹9,20,000 | HRA Received: ₹3,68,000
Standard Deduction u/s 16(ia): ₹75,000 (New Regime) / ₹50,000 (Old Regime)

TDS Deducted & Deposited (Part A): ₹1,96,000 across Q1–Q4.
Chapter VI-A Declared with Employer: Section 80C (EPF + ELSS): ₹96,000. Section 80CCD(1B) NPS Tier-1: ₹25,000.`,
    },
    {
      id: "doc-ais-2526",
      title: "AIS & Form 26AS Summary (FY 2025-26).csv",
      docType: "ais",
      text: `Annual Information Statement (AIS) — FY 2025-26
1. Salary TDS Reported by FinTech Systems India: ₹1,96,000 (Matched with Form 16 Part A)
2. Savings Bank Interest (HDFC + ICICI): ₹18,450 (Taxable under Income from Other Sources; eligible for ₹10,000 Sec 80TTA in Old Regime)
3. Equity Dividend Income: ₹12,200 (TDS: ₹0)
4. Mutual Fund LTCG / Redemption Notice: ₹0 flagged`,
    },
    {
      id: "doc-receipts-80d",
      title: "Rent & 80D Mediclaim Proofs (FY 2025-26).txt",
      docType: "receipt",
      text: `HRA Rent Receipts — Bengaluru (Metro): Monthly Rent ₹24,000 | Annual Rent Paid: ₹2,88,000. Landlord PAN verified on file.
Section 80D Health Insurance Policy (HDFC ERGO Optima Secure): Self & Family Premium Paid: ₹22,000. Preventive Health Checkup: ₹3,000 (Total ₹25,000).`,
    },
  ];

  return samples.map((s) => ({
    id: s.id,
    title: s.title,
    docType: s.docType,
    sizeBytes: new Blob([s.text]).size,
    uploadedAt: new Date("2026-12-20T10:30:00Z").toISOString(),
    chunks: chunkText(s.id, s.title, s.docType, s.text),
    extracted: extractFinancialSignals(s.text),
  }));
}

export function loadDocumentVault(): VaultDocument[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as VaultDocument[];
      if (Array.isArray(parsed) && parsed.length > 0) return parsed;
    }
  } catch {
    // ignore storage errors
  }
  const seeded = makeSampleDocs();
  saveDocumentVault(seeded);
  return seeded;
}

export function saveDocumentVault(docs: VaultDocument[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(docs));
  } catch {
    // ignore quota errors
  }
}

export function resetSampleDocumentVault(): VaultDocument[] {
  const seeded = makeSampleDocs();
  saveDocumentVault(seeded);
  return seeded;
}

/** Extract readable text from an uploaded file (supports TXT/CSV/JSON/MD and basic PDF text streams). */
export async function extractTextFromFile(file: File): Promise<string> {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  if (ext === "pdf") {
    const buf = await file.arrayBuffer();
    const raw = new TextDecoder("latin1").decode(buf);
    // Extract readable ASCII runs / PDF text operators `( ... )`
    const literals = Array.from(raw.matchAll(/\(([^()\\]{3,160})\)/g)).map((m) => m[1]);
    const cleaned = literals
      .join(" ")
      .replace(/[^\x20-\x7E\n₹]/g, " ")
      .replace(/\s{2,}/g, " ")
      .trim();
    if (cleaned.length >= 40) return cleaned;
    return `Uploaded PDF: ${file.name} (${Math.round(file.size / 1024)} KB). Binary/scanned PDF detected — add key figures or paste summary text for full clause indexing.`;
  }
  return await file.text();
}

export function addDocumentToVault(title: string, text: string, sizeBytes?: number): VaultDocument[] {
  const docs = loadDocumentVault();
  const id = `doc-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
  const docType = inferDocType(title, text);
  const newDoc: VaultDocument = {
    id,
    title,
    docType,
    sizeBytes: sizeBytes ?? new Blob([text]).size,
    uploadedAt: new Date().toISOString(),
    chunks: chunkText(id, title, docType, text),
    extracted: extractFinancialSignals(text),
  };
  const next = [newDoc, ...docs];
  saveDocumentVault(next);
  return next;
}

export function removeDocumentFromVault(docId: string): VaultDocument[] {
  const next = loadDocumentVault().filter((d) => d.id !== docId);
  saveDocumentVault(next);
  return next;
}

function tokenize(s: string): string[] {
  return s
    .toLowerCase()
    .replace(/[^a-z0-9₹]+/g, " ")
    .split(/\s+/)
    .filter((w) => w.length >= 2);
}

export interface VaultSearchHit {
  chunk: VaultDocChunk;
  score: number;
}

/** Hybrid keyword + phrase similarity search over all uploaded document chunks. */
export function searchDocumentVault(query: string, topK = 4): VaultSearchHit[] {
  const docs = loadDocumentVault();
  const qTokens = tokenize(query);
  if (qTokens.length === 0) {
    return docs.flatMap((d) => d.chunks.slice(0, 1)).slice(0, topK).map((chunk) => ({ chunk, score: 0.6 }));
  }

  const hits: VaultSearchHit[] = [];
  for (const doc of docs) {
    for (const chunk of doc.chunks) {
      const haystack = `${chunk.docTitle} ${chunk.text}`.toLowerCase();
      let matched = 0;
      for (const tok of qTokens) {
        if (haystack.includes(tok)) matched += 1;
      }
      if (matched > 0) {
        const score = Math.min(0.99, matched / qTokens.length + (haystack.includes(query.toLowerCase()) ? 0.25 : 0));
        hits.push({ chunk, score });
      }
    }
  }
  return hits.sort((a, b) => b.score - a.score).slice(0, topK);
}

export function searchTaxRules(query: string, topK = 3): TaxRule[] {
  const q = query.toLowerCase();
  const scored = TAX_RULES_FY25_26.map((rule) => {
    let score = 0;
    for (const kw of rule.keywords) {
      if (q.includes(kw)) score += 2;
    }
    if (q.includes(rule.section.toLowerCase())) score += 3;
    return { rule, score };
  });
  const matched = scored.filter((s) => s.score > 0).sort((a, b) => b.score - a.score).map((s) => s.rule);
  return (matched.length > 0 ? matched : TAX_RULES_FY25_26.slice(0, 2)).slice(0, topK);
}
