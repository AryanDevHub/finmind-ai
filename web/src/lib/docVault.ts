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
  /** True only for synthetic demo fixtures loaded in Guest Mode (or explicit demo preview). */
  isDemoSample?: boolean;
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

export interface VaultScope {
  userId?: string;
  isGuest?: boolean;
}

export interface TaxRule {
  id: string;
  section: string;
  fy: string;
  title: string;
  summary: string;
  keywords: string[];
}

export const LEGACY_STORAGE_KEY = "finmind_doc_vault_v1";
export const MAX_TEXT_UPLOAD_BYTES = 2 * 1024 * 1024; // 2 MB
export const MAX_PDF_UPLOAD_BYTES = 5 * 1024 * 1024; // 5 MB
export const ALLOWED_UPLOAD_EXTS = new Set(["pdf", "csv", "txt", "md", "json"]);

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

export function vaultStorageKey(scope?: VaultScope): string {
  if (!scope || scope.isGuest) return "finmind_doc_vault_v2:guest";
  const safeId = (scope.userId ?? "anonymous").replace(/[^A-Za-z0-9_-]/g, "");
  return `finmind_doc_vault_v2:user:${safeId}`;
}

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
      /(?:gross\s*(?:salary|income|total)|total\s*ctc|annual\s*salary)\D{0,24}₹?\s*([\d,]{4,})/i,
    ]),
    tdsDeducted: parseINRFromText(text, [
      /(?:tds\s*(?:deducted|reported)?|total\s*tax\s*deducted)\D{0,40}₹?\s*([\d,]{3,})/i,
    ]),
    deduction80C: parseINRFromText(text, [/(?:80c|epf|elss|ppf)\D{0,28}₹?\s*([\d,]{3,})/i]),
    deduction80D: parseINRFromText(text, [/(?:80d|health\s*insurance|mediclaim)\D{0,32}₹?\s*([\d,]{3,})/i]),
    nps80CCD: parseINRFromText(text, [/(?:80ccd|nps)\D{0,28}₹?\s*([\d,]{3,})/i]),
    annualRent: parseINRFromText(text, [/(?:annual\s*rent|total\s*rent\s*paid)\D{0,24}₹?\s*([\d,]{4,})/i]),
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

/** Explicit synthetic demo fixtures — NEVER auto-loaded for authenticated users. */
export function makeSampleDemoDocs(): VaultDocument[] {
  const samples: Array<{ id: string; title: string; docType: VaultDocChunk["docType"]; text: string }> = [
    {
      id: "demo-form16-2526",
      title: "[DEMO] Form 16 — Part A & B (FY 2025-26).pdf",
      docType: "form16",
      text: `DEMO SAMPLE DOCUMENT — NOT REAL TAX DATA
Employer: Sample Tech India Pvt Ltd | Assessment Year: 2026-27 (FY 2025-26)
Gross Salary (Sec 17(1)): ₹18,40,000 | Basic Salary: ₹9,20,000 | HRA Received: ₹3,68,000
Standard Deduction u/s 16(ia): ₹75,000 (New Regime) / ₹50,000 (Old Regime)

TDS Deducted & Deposited (Part A): ₹1,96,000 across Q1–Q4.
Chapter VI-A Declared with Employer: Section 80C (EPF + ELSS): ₹96,000. Section 80CCD(1B) NPS Tier-1: ₹25,000.`,
    },
    {
      id: "demo-ais-2526",
      title: "[DEMO] AIS & Form 26AS Summary (FY 2025-26).csv",
      docType: "ais",
      text: `DEMO SAMPLE DOCUMENT — NOT REAL TAX DATA
Annual Information Statement (AIS) — FY 2025-26
1. Salary TDS Reported: ₹1,96,000
2. Savings Bank Interest: ₹18,450
3. Equity Dividend Income: ₹12,200 (TDS: ₹0)`,
    },
    {
      id: "demo-receipts-80d",
      title: "[DEMO] Rent & 80D Mediclaim Proofs (FY 2025-26).txt",
      docType: "receipt",
      text: `DEMO SAMPLE DOCUMENT — NOT REAL TAX DATA
HRA Rent Receipts (Metro): Monthly Rent ₹24,000 | Annual Rent Paid: ₹2,88,000.
Section 80D Health Insurance: ₹25,000.`,
    },
  ];

  return samples.map((s) => ({
    id: s.id,
    title: s.title,
    docType: s.docType,
    sizeBytes: new Blob([s.text]).size,
    uploadedAt: new Date("2026-12-20T10:30:00Z").toISOString(),
    isDemoSample: true,
    chunks: chunkText(s.id, s.title, s.docType, s.text),
    extracted: extractFinancialSignals(s.text),
  }));
}

function readRawArray(key: string): VaultDocument[] | null {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as unknown;
    return Array.isArray(parsed) ? (parsed as VaultDocument[]) : null;
  } catch {
    return null;
  }
}

export function loadDocumentVault(scope?: VaultScope): VaultDocument[] {
  const key = vaultStorageKey(scope);
  const stored = readRawArray(key);
  if (stored !== null) {
    // Strictly exclude demo samples from authenticated accounts even if manually imported.
    if (scope && !scope.isGuest) {
      return stored.filter((d) => !d.isDemoSample);
    }
    return stored;
  }
  // Demo samples are allowed ONLY in explicit guest demo mode.
  if (scope?.isGuest) {
    const seeded = makeSampleDemoDocs();
    saveDocumentVault(seeded, scope);
    return seeded;
  }
  return [];
}

export function saveDocumentVault(docs: VaultDocument[], scope?: VaultScope): void {
  try {
    localStorage.setItem(vaultStorageKey(scope), JSON.stringify(docs));
  } catch {
    // ignore quota errors
  }
}

export function clearDocumentVault(scope?: VaultScope): VaultDocument[] {
  try {
    localStorage.removeItem(vaultStorageKey(scope));
  } catch {
    // ignore
  }
  return [];
}

export function resetSampleDocumentVault(scope?: VaultScope): VaultDocument[] {
  if (!scope?.isGuest) {
    throw new Error("Sample demo documents can only be loaded in Guest Demo Mode.");
  }
  const seeded = makeSampleDemoDocs();
  saveDocumentVault(seeded, scope);
  return seeded;
}

// ── Explicit Legacy Vault Migration / Export / Deletion (no silent migration) ──
export function readLegacyVault(): VaultDocument[] {
  return readRawArray(LEGACY_STORAGE_KEY) ?? [];
}

export function hasLegacyVault(): boolean {
  return readLegacyVault().length > 0;
}

export function deleteLegacyVault(): void {
  try {
    localStorage.removeItem(LEGACY_STORAGE_KEY);
  } catch {
    // ignore
  }
}

export function exportVaultJson(docs: VaultDocument[]): string {
  return JSON.stringify(
    {
      schema: "finmind-doc-vault-export-v1",
      exportedAt: new Date().toISOString(),
      documentCount: docs.length,
      documents: docs,
    },
    null,
    2
  );
}

export function importLegacyVaultIntoScope(scope: VaultScope): { imported: number; skippedDemo: number; docs: VaultDocument[] } {
  const legacy = readLegacyVault();
  const current = loadDocumentVault(scope);
  const existingIds = new Set(current.map((d) => d.id));
  const candidates = scope.isGuest
    ? legacy
    : legacy.filter((d) => !d.isDemoSample && !d.id.startsWith("doc-form16-2526") && !d.id.startsWith("doc-ais-2526") && !d.id.startsWith("doc-receipts-80d"));
  const skippedDemo = legacy.length - candidates.length;
  const fresh = candidates.filter((d) => !existingIds.has(d.id));
  const merged = [...fresh, ...current];
  saveDocumentVault(merged, scope);
  deleteLegacyVault();
  return { imported: fresh.length, skippedDemo, docs: merged };
}

/** Validate & extract readable text from an uploaded file (explicit errors on unsupported/unreadable files). */
export async function extractTextFromFile(file: File): Promise<string> {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  if (!ALLOWED_UPLOAD_EXTS.has(ext)) {
    throw new Error(`Unsupported file type ".${ext || "unknown"}". Allowed: .pdf, .csv, .txt, .md, .json.`);
  }
  const limit = ext === "pdf" ? MAX_PDF_UPLOAD_BYTES : MAX_TEXT_UPLOAD_BYTES;
  if (file.size === 0) {
    throw new Error(`"${file.name}" is empty.`);
  }
  if (file.size > limit) {
    throw new Error(`"${file.name}" exceeds the ${Math.round(limit / (1024 * 1024))} MB local preview limit.`);
  }
  if (ext === "pdf") {
    const buf = await file.arrayBuffer();
    const raw = new TextDecoder("latin1").decode(buf);
    if (!raw.startsWith("%PDF-")) {
      throw new Error(`"${file.name}" is not a valid PDF file.`);
    }
    const literals = Array.from(raw.matchAll(/\(([^()\\]{3,160})\)/g)).map((m) => m[1]);
    const cleaned = literals
      .join(" ")
      .replace(/[^\x20-\x7E\n₹]/g, " ")
      .replace(/\s{2,}/g, " ")
      .trim();
    if (cleaned.length < 40) {
      throw new Error(
        `Could not extract readable text from "${file.name}" (it may be scanned or compressed). Paste the extracted text manually instead.`
      );
    }
    return cleaned;
  }
  return await file.text();
}

export function addDocumentToVault(title: string, text: string, sizeBytes?: number, scope?: VaultScope): VaultDocument[] {
  const trimmedTitle = title.trim();
  const trimmedText = text.trim();
  if (!trimmedTitle || !trimmedText) {
    throw new Error("Document title and text are required.");
  }
  const docs = loadDocumentVault(scope);
  const id = `doc-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
  const docType = inferDocType(trimmedTitle, trimmedText);
  const newDoc: VaultDocument = {
    id,
    title: trimmedTitle,
    docType,
    sizeBytes: sizeBytes ?? new Blob([trimmedText]).size,
    uploadedAt: new Date().toISOString(),
    isDemoSample: false,
    chunks: chunkText(id, trimmedTitle, docType, trimmedText),
    extracted: extractFinancialSignals(trimmedText),
  };
  const next = [newDoc, ...docs];
  saveDocumentVault(next, scope);
  return next;
}

export function removeDocumentFromVault(docId: string, scope?: VaultScope): VaultDocument[] {
  const next = loadDocumentVault(scope).filter((d) => d.id !== docId);
  saveDocumentVault(next, scope);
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

/** Local keyword search over chunks in the current user's scoped browser vault. */
export function searchDocumentVault(query: string, topK = 4, scope?: VaultScope): VaultSearchHit[] {
  const docs = loadDocumentVault(scope);
  if (docs.length === 0) return [];
  const qTokens = tokenize(query);
  if (qTokens.length === 0) return [];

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
  return matched.slice(0, topK);
}
