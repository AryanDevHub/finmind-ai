import clsx from "clsx";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  RotateCcw,
  Scale,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  addDocumentToVault,
  extractTextFromFile,
  loadDocumentVault,
  removeDocumentFromVault,
  resetSampleDocumentVault,
  type VaultDocument,
} from "@/lib/docVault";
import { formatINR } from "@/lib/format";
import { spring } from "@/lib/motion";
import { useTransactions } from "@/lib/queries";
import {
  computeTaxComparison,
  deriveTaxProfileFromSources,
  findTaxSavingGaps,
  runAuditReconciliation,
  type TaxProfileInput,
} from "@/lib/taxEngine";

interface Props {
  onOpenChat: () => void;
}

const DOC_BADGE: Record<VaultDocument["docType"], string> = {
  form16: "FORM 16",
  ais: "AIS / 26AS",
  receipt: "80D / HRA",
  invoice: "INVOICE",
  statement: "STATEMENT",
  other: "DOCUMENT",
};

export function TaxCaView({ onOpenChat }: Props) {
  const { data: transactions = [] } = useTransactions();
  const [docs, setDocs] = useState<VaultDocument[]>(() => loadDocumentVault());
  const [uploading, setUploading] = useState(false);
  const [pasteOpen, setPasteOpen] = useState(false);
  const [docTitle, setDocTitle] = useState("");
  const [docBody, setDocBody] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const derivedProfile = useMemo(
    () => deriveTaxProfileFromSources(docs, transactions),
    [docs, transactions]
  );
  const [profile, setProfile] = useState<TaxProfileInput>(derivedProfile);

  useEffect(() => {
    setProfile(derivedProfile);
  }, [derivedProfile]);

  const comparison = useMemo(() => computeTaxComparison(profile), [profile]);
  const gaps = useMemo(() => findTaxSavingGaps(profile), [profile]);
  const audit = useMemo(() => runAuditReconciliation(docs, transactions), [docs, transactions]);

  const handleFiles = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploading(true);
    try {
      let latest = docs;
      for (const file of Array.from(files)) {
        const text = await extractTextFromFile(file);
        latest = addDocumentToVault(file.name, text, file.size);
      }
      setDocs(latest);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handlePasteAdd = () => {
    if (!docTitle.trim() || !docBody.trim()) return;
    const next = addDocumentToVault(docTitle.trim(), docBody.trim());
    setDocs(next);
    setDocTitle("");
    setDocBody("");
    setPasteOpen(false);
  };

  const exportAuditPack = () => {
    const rows: string[][] = [
      ["Section", "Item", "Status / Value", "Details"],
      ["Tax Summary", "Recommended Regime", comparison.recommended.toUpperCase(), `Saves ${formatINR(comparison.savingsINR)}`],
      ["Tax Summary", "New Regime Tax (FY 25-26)", String(comparison.newRegime.totalTaxLiability), `Taxable: ${comparison.newRegime.taxableIncome}`],
      ["Tax Summary", "Old Regime Tax (FY 25-26)", String(comparison.oldRegime.totalTaxLiability), `Taxable: ${comparison.oldRegime.taxableIncome}`],
      ["Tax Summary", "TDS Paid", String(profile.tdsPaid), "From Form 16 / AIS"],
      ...audit.checks.map((c) => ["Audit Check", c.title, c.status.toUpperCase(), c.detail]),
      ...docs.map((d) => ["Document Vault", d.title, d.docType.toUpperCase(), `${d.chunks.length} chunks indexed`]),
    ];
    const csv = rows
      .map((r) => r.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(","))
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "finmind-ca-audit-pack-fy25-26.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const winner = comparison.recommended === "new" ? comparison.newRegime : comparison.oldRegime;

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <section className="hero-card p-6">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald/30 bg-emerald/10 px-3 py-1 text-[11px] font-semibold text-emerald">
              <Scale className="h-3.5 w-3.5" />
              <span>Personal AI CA · FY 2025-26 (AY 2026-27)</span>
            </div>
            <h1 className="mt-3 text-2xl font-extrabold tracking-tight text-ink-1">
              Document RAG, Tax Optimizer & Audit Pack
            </h1>
            <p className="mt-1 max-w-2xl text-xs leading-relaxed text-ink-3">
              Upload Form 16, AIS/26AS, rent receipts, or GST invoices. FinMind indexes every clause for Document RAG
              and runs deterministic Indian Income Tax & audit reconciliation against your live ledger.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <button type="button" onClick={onOpenChat} className="btn-forest">
              <Sparkles className="h-3.5 w-3.5 text-mint" />
              <span>Ask AI CA</span>
            </button>
            <button type="button" onClick={exportAuditPack} className="btn-secondary">
              <Download className="h-3.5 w-3.5" />
              <span>Export Audit Pack</span>
            </button>
          </div>
        </div>

        {/* 3 KPI Strip */}
        <div className="mt-6 grid gap-3 sm:grid-cols-3">
          <div className="rounded-2xl border border-border bg-surface/70 p-4">
            <p className="label">Recommended Regime</p>
            <p className="mt-1.5 text-base font-bold text-ink-1">{winner.label}</p>
            <p className="num mt-0.5 text-xs font-semibold text-emerald">
              Saves {formatINR(comparison.savingsINR)} vs alternative
            </p>
          </div>
          <div className="rounded-2xl border border-border bg-surface/70 p-4">
            <p className="label">Estimated Tax Liability</p>
            <p className="num mt-1.5 text-xl font-extrabold text-ink-1">{formatINR(winner.totalTaxLiability)}</p>
            <p className="num mt-0.5 text-xs text-ink-3">
              {winner.netPayableOrRefund <= 0
                ? `Est. Refund ${formatINR(Math.abs(winner.netPayableOrRefund))}`
                : `Balance Payable ${formatINR(winner.netPayableOrRefund)}`}
            </p>
          </div>
          <div className="rounded-2xl border border-border bg-surface/70 p-4">
            <p className="label">Audit Readiness Score</p>
            <p className="num mt-1.5 text-xl font-extrabold text-ink-1">{audit.score}%</p>
            <p className="mt-0.5 text-xs text-ink-3">
              {docs.length} document(s) · {docs.reduce((s, d) => s + d.chunks.length, 0)} RAG chunks
            </p>
          </div>
        </div>
      </section>

      {/* Main Grid: Document Vault + Tax Regime Optimizer */}
      <div className="grid gap-6 lg:grid-cols-[1.05fr_1fr]">
        {/* Left: Document Vault */}
        <section className="glass-static p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-ink-1">Document Vault (RAG Index)</h2>
              <p className="text-[11px] text-ink-3">PDF, CSV, TXT, or JSON statements — chunked locally for instant AI retrieval.</p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setPasteOpen((p) => !p)}
                className="btn-ghost px-3 py-1.5 text-[11px]"
              >
                {pasteOpen ? "Cancel" : "+ Paste Text"}
              </button>
              <button
                type="button"
                onClick={() => setDocs(resetSampleDocumentVault())}
                title="Reset sample CA documents"
                className="btn-ghost px-2.5 py-1.5 text-[11px]"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {/* Dropzone / Upload Button */}
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              void handleFiles(e.dataTransfer.files);
            }}
            className="mt-4 flex flex-col items-center justify-center rounded-2xl border border-dashed border-border-strong bg-surface/60 px-4 py-5 text-center"
          >
            <Upload className="h-5 w-5 text-emerald" />
            <p className="mt-2 text-xs font-semibold text-ink-1">
              {uploading ? "Indexing document chunks…" : "Drop Form 16, AIS/26AS, or Receipts here"}
            </p>
            <p className="mt-0.5 text-[11px] text-ink-3">Supports .pdf, .csv, .txt, .md, .json</p>
            <input
              ref={fileRef}
              type="file"
              multiple
              accept=".pdf,.csv,.txt,.md,.json"
              className="hidden"
              onChange={(e) => void handleFiles(e.target.files)}
            />
            <button
              type="button"
              onClick={() => fileRef.current?.click()}
              className="btn-primary mt-3 px-4 py-1.5 text-xs"
            >
              Choose Files
            </button>
          </div>

          {pasteOpen && (
            <div className="mt-3 space-y-2 rounded-2xl border border-border bg-surface p-3">
              <input
                value={docTitle}
                onChange={(e) => setDocTitle(e.target.value)}
                placeholder="Document title (e.g. FY25-26 Freelance Invoice)"
                className="field py-2 text-xs"
              />
              <textarea
                rows={3}
                value={docBody}
                onChange={(e) => setDocBody(e.target.value)}
                placeholder="Paste clause text, TDS summary, or receipt details..."
                className="field py-2 text-xs"
              />
              <button type="button" onClick={handlePasteAdd} className="btn-forest px-4 py-1.5 text-xs">
                Index into Vault
              </button>
            </div>
          )}

          {/* Indexed Documents List */}
          <ul className="mt-4 space-y-2.5">
            {docs.map((doc) => (
              <li
                key={doc.id}
                className="flex items-start justify-between gap-3 rounded-2xl border border-border bg-surface/50 p-3.5"
              >
                <div className="flex min-w-0 items-start gap-3">
                  <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-border bg-card text-emerald">
                    <FileText className="h-4 w-4" />
                  </span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="truncate text-xs font-semibold text-ink-1">{doc.title}</p>
                      <span className="rounded-md border border-emerald/25 bg-emerald/10 px-1.5 py-0.5 text-[10px] font-bold text-emerald">
                        {DOC_BADGE[doc.docType]}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-[11px] text-ink-3">
                      {doc.chunks[0]?.text ?? "Indexed"}
                    </p>
                    <p className="num mt-1 text-[10px] text-ink-4">
                      {doc.chunks.length} chunk(s) · {(doc.sizeBytes / 1024).toFixed(1)} KB
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setDocs(removeDocumentFromVault(doc.id))}
                  aria-label={`Remove ${doc.title}`}
                  className="rounded-lg p-1.5 text-ink-4 transition-colors hover:bg-danger/10 hover:text-danger"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        </section>

        {/* Right: Deterministic Tax Regime Optimizer & Gap Finder */}
        <section className="space-y-5">
          <div className="glass-static p-5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-ink-1">Old vs. New Regime Optimizer</h2>
                <p className="text-[11px] text-ink-3">Auto-filled from your Document Vault & ledger; tweak to simulate.</p>
              </div>
              <span className="num rounded-full border border-border bg-surface px-2.5 py-1 text-[10px] font-semibold text-ink-2">
                FY 2025-26
              </span>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-3">
              {(
                [
                  ["grossSalary", "Gross Salary (₹)"],
                  ["otherIncome", "Interest / Other (₹)"],
                  ["deduction80C", "Sec 80C (Max 1.5L)"],
                  ["deduction80D", "Sec 80D Health (₹)"],
                  ["nps80CCD1B", "NPS 80CCD(1B) (₹)"],
                  ["hraExemption", "HRA Exemption (₹)"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="block">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-ink-3">{label}</span>
                  <input
                    type="number"
                    value={profile[key]}
                    onChange={(e) =>
                      setProfile((p) => ({ ...p, [key]: Math.max(0, Number(e.target.value) || 0) }))
                    }
                    className="field num mt-1 py-1.5 text-xs"
                  />
                </label>
              ))}
            </div>

            {/* Side-by-side Regime Cards */}
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {[comparison.newRegime, comparison.oldRegime].map((r) => {
                const isBest = r.regime === comparison.recommended;
                return (
                  <motion.div
                    key={r.regime}
                    transition={spring}
                    className={clsx(
                      "rounded-2xl border p-3.5",
                      isBest ? "border-emerald/50 bg-emerald/10" : "border-border bg-surface/60"
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-ink-1">{r.label}</span>
                      {isBest && (
                        <span className="rounded-full bg-emerald px-2 py-0.5 text-[9px] font-bold uppercase text-void">
                          Best
                        </span>
                      )}
                    </div>
                    <p className="num mt-2 text-lg font-extrabold text-ink-1">{formatINR(r.totalTaxLiability)}</p>
                    <p className="num mt-0.5 text-[11px] text-ink-3">
                      Taxable: {formatINR(r.taxableIncome)} · Eff. {r.effectiveRatePct.toFixed(1)}%
                    </p>
                  </motion.div>
                );
              })}
            </div>
          </div>

          {/* Tax-Saving Gap Finder */}
          <div className="glass-static p-5">
            <h2 className="text-sm font-bold text-ink-1">Tax-Saving Gap Finder (Old Regime)</h2>
            <p className="text-[11px] text-ink-3">Unused statutory limits you can still claim before March 31.</p>
            <ul className="mt-3 space-y-3">
              {gaps.map((g) => {
                const pct = Math.min(100, Math.round((g.used / g.limit) * 100));
                return (
                  <li key={g.section} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-ink-1">
                        {g.section} · <span className="font-normal text-ink-3">{g.title}</span>
                      </span>
                      <span className="num text-[11px] font-semibold text-emerald">
                        {g.remaining > 0 ? `Save ${formatINR(g.potentialTaxSaved)}` : "Maxed"}
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface">
                      <div
                        className="h-full rounded-full bg-emerald transition-[width] duration-300 ease-[var(--ease-out)]"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <div className="num flex justify-between text-[10px] text-ink-4">
                      <span>Used: {formatINR(g.used)}</span>
                      <span>Cap: {formatINR(g.limit)}</span>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        </section>
      </div>

      {/* Audit & Reconciliation Checklist */}
      <section className="glass-static p-5">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-ink-1">Audit & Compliance Reconciliation</h2>
            <p className="text-[11px] text-ink-3">Cross-checks Form 16, AIS/26AS, Rent/80D proofs, and ML Fraud flags.</p>
          </div>
        </div>
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          {audit.checks.map((c) => (
            <div key={c.id} className="flex items-start gap-3 rounded-2xl border border-border bg-surface/50 p-3.5">
              {c.status === "cleared" ? (
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald" />
              ) : c.status === "warning" ? (
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
              ) : (
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-danger" />
              )}
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <p className="text-xs font-semibold text-ink-1">{c.title}</p>
                  <span className="text-[10px] uppercase tracking-wider text-ink-4">{c.source}</span>
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-ink-3">{c.detail}</p>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
