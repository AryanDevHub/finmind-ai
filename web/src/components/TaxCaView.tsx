import clsx from "clsx";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  HelpCircle,
  RotateCcw,
  Scale,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  addDocumentToVault,
  deleteLegacyVault,
  exportVaultJson,
  extractTextFromFile,
  hasLegacyVault,
  loadDocumentVault,
  readLegacyVault,
  removeDocumentFromVault,
  resetSampleDocumentVault,
  type VaultDocument,
  type VaultScope,
} from "@/lib/docVault";
import { BackendTaxWorkspace } from "./BackendTaxWorkspace";
import { DocumentsWorkspace } from "./DocumentsWorkspace";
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
  userId?: string;
  isGuest?: boolean;
}

const DOC_BADGE: Record<VaultDocument["docType"], string> = {
  form16: "FORM 16",
  ais: "AIS / 26AS",
  receipt: "80D / HRA",
  invoice: "INVOICE",
  statement: "STATEMENT",
  other: "DOCUMENT",
};

function downloadFile(content: string, filename: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function TaxCaView({ onOpenChat, userId, isGuest = false }: Props) {
  const scope: VaultScope = useMemo(() => ({ userId, isGuest }), [userId, isGuest]);
  const { data: transactions = [] } = useTransactions();
  const [docs, setDocs] = useState<VaultDocument[]>(() => loadDocumentVault(scope));
  const [legacyExists, setLegacyExists] = useState<boolean>(() => !isGuest && hasLegacyVault());
  const [uploading, setUploading] = useState(false);
  const [vaultError, setVaultError] = useState<string | null>(null);
  const [vaultNotice, setVaultNotice] = useState<string | null>(null);
  const [pasteOpen, setPasteOpen] = useState(false);
  const [docTitle, setDocTitle] = useState("");
  const [docBody, setDocBody] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setDocs(loadDocumentVault(scope));
    setLegacyExists(!isGuest && hasLegacyVault());
    setVaultError(null);
    setVaultNotice(null);
  }, [scope, isGuest]);

  const derivedProfile = useMemo(() => deriveTaxProfileFromSources(docs), [docs]);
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
    setVaultError(null);
    setVaultNotice(null);
    const errors: string[] = [];
    let added = 0;
    try {
      let latest = docs;
      for (const file of Array.from(files)) {
        try {
          const text = await extractTextFromFile(file);
          latest = addDocumentToVault(file.name, text, file.size, scope);
          added += 1;
        } catch (err) {
          errors.push(err instanceof Error ? err.message : `Failed to process "${file.name}".`);
        }
      }
      setDocs(latest);
      if (added > 0) setVaultNotice(`Indexed ${added} document(s) in browser-local storage.`);
      if (errors.length > 0) setVaultError(errors.join(" "));
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handlePasteAdd = () => {
    setVaultError(null);
    try {
      const next = addDocumentToVault(docTitle, docBody, undefined, scope);
      setDocs(next);
      setDocTitle("");
      setDocBody("");
      setPasteOpen(false);
      setVaultNotice("Indexed pasted document in browser-local storage.");
    } catch (err) {
      setVaultError(err instanceof Error ? err.message : "Could not index document.");
    }
  };

  const exportAuditPack = () => {
    const recLabel =
      comparison.status === "incomplete" || !comparison.newRegime || !comparison.oldRegime
        ? "INCOMPLETE"
        : (comparison.recommended ?? "unknown").toUpperCase();
    const rows: string[][] = [
      ["Section", "Item", "Status / Value", "Details"],
      ["Meta", "Engine Version", comparison.engineVersion, `${comparison.financialYear} (${comparison.currency})`],
      ["Tax Summary", "Recommended Regime", recLabel, comparison.savingsINR !== null ? `Saves ${formatINR(comparison.savingsINR)}` : "Gross salary unknown"],
      ["Tax Summary", "New Regime Tax (FY 25-26)", comparison.newRegime ? String(comparison.newRegime.totalTaxLiability) : "UNKNOWN", comparison.newRegime ? `Taxable: ${comparison.newRegime.taxableIncome}` : "Incomplete profile"],
      ["Tax Summary", "Old Regime Tax (FY 25-26)", comparison.oldRegime ? String(comparison.oldRegime.totalTaxLiability) : "UNKNOWN", comparison.oldRegime ? `Taxable: ${comparison.oldRegime.taxableIncome}` : "Incomplete profile"],
      ["Tax Summary", "TDS Paid", profile.tdsPaid !== null ? String(profile.tdsPaid) : "UNKNOWN", "From extracted Form 16 / AIS or manual input"],
      ...audit.checks.map((c) => ["Audit Check", c.title, c.status.toUpperCase(), c.detail]),
      ...docs.map((d) => ["Document Vault", d.title, d.docType.toUpperCase(), `${d.chunks.length} chunks (browser-local)`]),
    ];
    const csv = rows
      .map((r) => r.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(","))
      .join("\n");
    downloadFile(csv, "finmind-ca-audit-pack-fy25-26.csv", "text/csv;charset=utf-8;");
  };

  const handleExportLegacy = () => {
    const legacy = readLegacyVault();
    downloadFile(exportVaultJson(legacy), "finmind-legacy-vault-export.json", "application/json");
    setVaultNotice(`Exported ${legacy.length} legacy browser document(s).`);
  };

  const handleDeleteLegacy = () => {
    deleteLegacyVault();
    setLegacyExists(false);
    setVaultNotice("Deleted legacy browser vault storage.");
  };

  const winner =
    comparison.status === "computed" && comparison.newRegime && comparison.oldRegime
      ? comparison.recommended === "new"
        ? comparison.newRegime
        : comparison.oldRegime
      : null;

  return (
    <div className="space-y-6">
      {/* Explicit Legacy Vault Migration Banner (never silent) */}
      {legacyExists && (
        <div
          role="region"
          aria-label="Legacy document vault migration"
          className="flex flex-col justify-between gap-3 rounded-2xl border border-amber-500/40 bg-amber-500/10 p-4 sm:flex-row sm:items-center"
        >
          <div className="flex items-start gap-2.5">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
            <div>
              <p className="text-xs font-bold text-ink-1">Legacy browser documents detected</p>
              <p className="text-[11px] text-ink-2">
                Older FinMind versions stored documents in a shared browser key. Nothing has been migrated automatically. Choose an action:
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={handleExportLegacy} className="btn-secondary px-3 py-1.5 text-[11px]">
              Export JSON
            </button>
            <button
              type="button"
              onClick={handleDeleteLegacy}
              className="rounded-xl border border-danger/40 bg-danger/10 px-3 py-1.5 text-[11px] font-semibold text-danger hover:bg-danger/20"
            >
              Delete Legacy Data
            </button>
          </div>
        </div>
      )}

      {/* Header Banner */}
      <section className="hero-card p-6">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex items-center gap-2 rounded-full border border-emerald/30 bg-emerald/10 px-3 py-1 text-[11px] font-semibold text-emerald">
                <Scale className="h-3.5 w-3.5" />
                <span>Tax Preview & Local Vault · FY 2025-26 (AY 2026-27)</span>
              </div>
              <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-[10px] font-semibold text-amber-500">
                {isGuest ? "Guest Demo Mode · Synthetic Samples" : "Backend Tax Engine Active · Uploads Gated Pending Live CI"}
              </span>
            </div>
            <h1 className="mt-3 text-2xl font-extrabold tracking-tight text-ink-1">
              Document Vault, Tax Comparison & Reconciliation
            </h1>
            <p className="mt-1 max-w-2xl text-xs leading-relaxed text-ink-3">
              Missing values stay <strong className="text-ink-2">unknown</strong>. Authenticated users run the
              deterministic server-side tax engine (<code className="text-ink-2">Decimal</code> / Sec 288A–B). Real
              production PDF uploads remain gated (<code className="text-ink-2">DOCS_REAL_UPLOADS_ENABLED=false</code>)
              until live PostgreSQL/Redis CI passes.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <button type="button" onClick={onOpenChat} className="btn-forest">
              <Sparkles className="h-3.5 w-3.5 text-mint" />
              <span>Ask AI CA</span>
            </button>
            <button type="button" onClick={exportAuditPack} className="btn-secondary">
              <Download className="h-3.5 w-3.5" />
              <span>Export Audit CSV</span>
            </button>
          </div>
        </div>

        {/* 3 KPI Strip */}
        <div className="mt-6 grid gap-3 sm:grid-cols-3">
          <div className="rounded-2xl border border-border bg-surface/70 p-4">
            <p className="label">Recommended Regime</p>
            <p className="mt-1.5 text-base font-bold text-ink-1">{winner ? winner.label : "Incomplete"}</p>
            <p className="num mt-0.5 text-xs font-semibold text-emerald">
              {winner && comparison.savingsINR !== null
                ? `Saves ${formatINR(comparison.savingsINR)} vs alternative`
                : "Enter gross salary to compute"}
            </p>
          </div>
          <div className="rounded-2xl border border-border bg-surface/70 p-4">
            <p className="label">Estimated Tax Liability</p>
            <p className="num mt-1.5 text-xl font-extrabold text-ink-1">
              {winner ? formatINR(winner.totalTaxLiability) : "Unknown"}
            </p>
            <p className="num mt-0.5 text-xs text-ink-3">
              {!winner
                ? "Requires gross salary"
                : winner.netPayableOrRefund === null
                ? "TDS paid unknown"
                : winner.netPayableOrRefund <= 0
                ? `Est. Refund ${formatINR(Math.abs(winner.netPayableOrRefund))}`
                : `Balance Payable ${formatINR(winner.netPayableOrRefund)}`}
            </p>
          </div>
          <div className="rounded-2xl border border-border bg-surface/70 p-4">
            <p className="label">Audit Readiness Score</p>
            <p className="num mt-1.5 text-xl font-extrabold text-ink-1">
              {audit.score !== null ? `${audit.score}%` : "Unknown"}
            </p>
            <p className="mt-0.5 text-xs text-ink-3">
              {docs.length} document(s) · {docs.reduce((s, d) => s + d.chunks.length, 0)} local chunk(s)
            </p>
          </div>
        </div>
      </section>

      {/* Real Backend-Integrated Document Intelligence Workspace (authenticated users) */}
      {!isGuest && <DocumentsWorkspace enabled={!isGuest} />}

      {/* Main Grid: Document Vault + Tax Regime Optimizer */}
      <div className="grid gap-6 lg:grid-cols-[1.05fr_1fr]">
        {/* Left: Document Vault */}
        <section className="glass-static p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-ink-1">Document Vault (Scoped Browser Index)</h2>
              <p className="text-[11px] text-ink-3">
                {isGuest
                  ? "Isolated guest demo vault — sample documents are clearly tagged."
                  : "Scoped strictly to your account ID on this browser. Never auto-seeded."}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {isGuest && (
                <button
                  type="button"
                  onClick={() => setPasteOpen((p) => !p)}
                  className="btn-ghost px-3 py-1.5 text-[11px]"
                >
                  {pasteOpen ? "Cancel" : "+ Paste Text"}
                </button>
              )}
              {isGuest && (
                <button
                  type="button"
                  onClick={() => setDocs(resetSampleDocumentVault(scope))}
                  title="Reset synthetic guest demo documents"
                  className="btn-ghost px-2.5 py-1.5 text-[11px]"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          {vaultError && (
            <p role="alert" className="mt-3 rounded-xl border border-danger/30 bg-danger/10 px-3 py-2 text-xs text-danger">
              {vaultError}
            </p>
          )}
          {vaultNotice && (
            <p className="mt-3 rounded-xl border border-emerald/30 bg-emerald/10 px-3 py-2 text-xs text-emerald">
              {vaultNotice}
            </p>
          )}

          {/* Dropzone / Upload Button (disabled for authenticated users until Phase 2 encrypted server storage) */}
          {!isGuest ? (
            <div className="mt-4 rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 text-center">
              <ShieldAlert className="mx-auto h-5 w-5 text-amber-500" />
              <p className="mt-2 text-xs font-semibold text-ink-1">
                Real document uploads are temporarily disabled
              </p>
              <p className="mt-1 text-[11px] leading-relaxed text-ink-2">
                Browser <code className="text-[10px]">localStorage</code> is an interim prototype, not a secure financial
                document store. Encrypted server-side upload and parsing ship in <strong>Phase 2</strong>. Use the
                manual calculator inputs on the right, or switch to Guest Demo Mode to preview synthetic documents.
              </p>
            </div>
          ) : (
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
                {uploading ? "Extracting and indexing…" : "Drop synthetic demo files here"}
              </p>
              <p className="mt-0.5 text-[11px] text-ink-3">Max 2 MB text (.csv, .txt, .md, .json) or 5 MB text-based .pdf</p>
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
          )}

          {pasteOpen && (
            <div className="mt-3 space-y-2 rounded-2xl border border-border bg-surface p-3">
              <input
                value={docTitle}
                onChange={(e) => setDocTitle(e.target.value)}
                placeholder="Document title (e.g. FY25-26 Form 16 Summary)"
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
                Index Locally
              </button>
            </div>
          )}

          {/* Indexed Documents List */}
          {docs.length === 0 ? (
            <p className="mt-4 rounded-xl border border-border bg-surface/40 px-4 py-6 text-center text-xs text-ink-3">
              No documents indexed yet. Upload or paste your own tax records to extract figures.
            </p>
          ) : (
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
                        {doc.isDemoSample && (
                          <span className="rounded-md border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-bold text-amber-500">
                            DEMO
                          </span>
                        )}
                      </div>
                      <p className="mt-1 line-clamp-2 text-[11px] text-ink-3">
                        {doc.chunks[0]?.text ?? "Empty"}
                      </p>
                      <p className="num mt-1 text-[10px] text-ink-4">
                        {doc.chunks.length} chunk(s) · {(doc.sizeBytes / 1024).toFixed(1)} KB
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setDocs(removeDocumentFromVault(doc.id, scope))}
                    aria-label={`Remove ${doc.title}`}
                    className="rounded-lg p-1.5 text-ink-4 transition-colors hover:bg-danger/10 hover:text-danger"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Right: Deterministic Tax Regime Optimizer & Gap Finder */}
        <section className="space-y-5">
          <div className="glass-static p-5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-ink-1">Old vs. New Regime Optimizer</h2>
                <p className="text-[11px] text-ink-3">
                  Prefilled only from extracted documents. Empty means unknown.
                </p>
              </div>
              <span className="num rounded-full border border-border bg-surface px-2.5 py-1 text-[10px] font-semibold text-ink-2">
                {comparison.financialYear}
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
                  ["tdsPaid", "TDS Paid (₹)"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="block">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-ink-3">{label}</span>
                  <input
                    type="number"
                    placeholder="Unknown"
                    value={profile[key] ?? ""}
                    onChange={(e) => {
                      const raw = e.target.value.trim();
                      setProfile((p) => ({
                        ...p,
                        [key]: raw === "" ? null : Math.max(0, Number(raw) || 0),
                      }));
                    }}
                    className="field num mt-1 py-1.5 text-xs"
                  />
                </label>
              ))}
            </div>

            {/* Side-by-side Regime Cards */}
            {comparison.status === "incomplete" || !comparison.newRegime || !comparison.oldRegime ? (
              <p className="mt-4 rounded-xl border border-border bg-surface/50 px-4 py-5 text-center text-xs text-ink-3">
                Enter your <strong className="text-ink-1">Gross Salary</strong> (or upload a Form 16 with extracted salary) to compare regimes.
              </p>
            ) : (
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
                            Lower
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
            )}
          </div>

          {/* Tax-Saving Gap Finder */}
          <div className="glass-static p-5">
            <h2 className="text-sm font-bold text-ink-1">Tax-Saving Gap Finder (Old Regime)</h2>
            <p className="text-[11px] text-ink-3">Unused statutory limits based strictly on known values.</p>
            <ul className="mt-3 space-y-3">
              {gaps.map((g) => {
                const pct = g.used !== null ? Math.min(100, Math.round((g.used / g.limit) * 100)) : 0;
                return (
                  <li key={g.section} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-ink-1">
                        {g.section} · <span className="font-normal text-ink-3">{g.title}</span>
                      </span>
                      <span className="num text-[11px] font-semibold text-emerald">
                        {g.remaining === null
                          ? "Unknown"
                          : g.remaining > 0
                          ? g.potentialTaxSaved !== null
                            ? `Est. Save ${formatINR(g.potentialTaxSaved)}`
                            : `${formatINR(g.remaining)} left`
                          : "Maxed"}
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface">
                      <div
                        className="h-full rounded-full bg-emerald transition-[width] duration-300 ease-[var(--ease-out)]"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <div className="num flex justify-between text-[10px] text-ink-4">
                      <span>Used: {g.used !== null ? formatINR(g.used) : "Unknown"}</span>
                      <span>Cap: {formatINR(g.limit)}</span>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        </section>
      </div>

      {/* Phase 3 Backend Deterministic Tax Engine (authenticated users only; Guest uses isolated demo) */}
      {!isGuest && <BackendTaxWorkspace />}

      {/* Legacy Audit & Reconciliation Checklist */}
      <section className="glass-static p-5">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-ink-1">Audit & Reconciliation Checks</h2>
            <p className="text-[11px] text-ink-3">Compares actual extracted Form 16 vs. AIS/26AS amounts and loaded ledger rows.</p>
          </div>
        </div>
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          {audit.checks.map((c) => (
            <div key={c.id} className="flex items-start gap-3 rounded-2xl border border-border bg-surface/50 p-3.5">
              {c.status === "cleared" ? (
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald" />
              ) : c.status === "warning" ? (
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
              ) : c.status === "unknown" ? (
                <HelpCircle className="mt-0.5 h-4 w-4 shrink-0 text-ink-4" />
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
