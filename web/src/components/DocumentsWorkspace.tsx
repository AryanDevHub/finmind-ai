import clsx from "clsx";
import {
  AlertTriangle,
  CheckCircle2,
  Edit3,
  FileText,
  Loader2,
  RefreshCw,
  Search,
  ShieldAlert,
  Trash2,
  Upload,
  XCircle,
} from "lucide-react";
import { useRef, useState } from "react";

import {
  useDocumentAction,
  useDocumentDetail,
  useDocumentsConfig,
  useDocumentsList,
  useReconciliationFindings,
  useResolveFinding,
  useRetrieveEvidence,
  useReviewFact,
  useUploadDocument,
  type ExtractedFact,
  type RetrievalHit,
} from "@/lib/documentsApi";
import { formatINR } from "@/lib/format";

const STATUS_STYLE: Record<string, string> = {
  COMPLETED: "border-emerald/30 bg-emerald/10 text-emerald",
  REVIEW_REQUIRED: "border-amber-500/30 bg-amber-500/10 text-amber-500",
  PROCESSING: "border-border-strong bg-surface text-ink-2",
  QUEUED: "border-border bg-surface text-ink-3",
  UPLOADED: "border-border bg-surface text-ink-3",
  FAILED: "border-danger/30 bg-danger/10 text-danger",
  CANCELLED: "border-border bg-surface text-ink-4",
};

const DOC_TYPES = [
  "", "form16", "ais_tis", "form26as", "bank_statement", "salary_slip", "csv_statement",
  "rent_receipt", "health_insurance_receipt", "investment_proof", "invoice", "uncertain", "unsupported",
];

function FactRow({
  fact,
  onSelectEvidence,
  onReview,
  busy,
}: {
  fact: ExtractedFact;
  onSelectEvidence: (page: number, quote: string) => void;
  onReview: (action: "confirm" | "correct" | "reject", corrected?: string) => void;
  busy: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(fact.user_corrected_value ?? fact.raw_value);
  const ev = fact.evidence[0];
  const displayVal =
    fact.user_corrected_value ??
    (fact.normalized_amount !== null && fact.currency === "INR"
      ? formatINR(fact.normalized_amount, { decimals: true })
      : fact.normalized_text ?? fact.raw_value);

  return (
    <li className="rounded-xl border border-border bg-surface/50 p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-3">
              {fact.field_key.replace(/_/g, " ")}
            </span>
            <span
              className={clsx(
                "rounded border px-1.5 py-0.5 text-[9px] font-bold uppercase",
                fact.validation_status === "confirmed"
                  ? "border-emerald/30 bg-emerald/10 text-emerald"
                  : fact.validation_status === "conflicting"
                  ? "border-danger/30 bg-danger/10 text-danger"
                  : fact.validation_status === "rejected"
                  ? "border-border bg-surface text-ink-4"
                  : "border-amber-500/30 bg-amber-500/10 text-amber-500"
              )}
            >
              {fact.validation_status}
            </span>
          </div>
          <p className="num mt-1 text-sm font-bold text-ink-1">{displayVal}</p>
          {fact.validation_note && <p className="mt-0.5 text-[10.5px] text-amber-500">{fact.validation_note}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            disabled={busy}
            onClick={() => onReview("confirm")}
            title="Confirm extracted value"
            className="rounded-lg p-1.5 text-ink-3 hover:bg-emerald/10 hover:text-emerald"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => setEditing((v) => !v)}
            title="Correct value"
            className="rounded-lg p-1.5 text-ink-3 hover:bg-surface hover:text-ink-1"
          >
            <Edit3 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onReview("reject")}
            title="Reject extracted value"
            className="rounded-lg p-1.5 text-ink-3 hover:bg-danger/10 hover:text-danger"
          >
            <XCircle className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {editing && (
        <div className="mt-2 flex items-center gap-2">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            className="field num py-1 text-xs"
            aria-label={`Correct ${fact.field_key}`}
          />
          <button
            type="button"
            disabled={busy || !draft.trim()}
            onClick={() => {
              onReview("correct", draft.trim());
              setEditing(false);
            }}
            className="btn-forest px-2.5 py-1 text-[11px]"
          >
            Save
          </button>
        </div>
      )}

      {ev && (
        <button
          type="button"
          onClick={() => onSelectEvidence(ev.page_number, ev.quote)}
          className="mt-2 block w-full truncate rounded-lg border border-border bg-card px-2 py-1 text-left text-[10.5px] text-ink-3 hover:border-emerald/40 hover:text-ink-1"
        >
          p.{ev.page_number}: &ldquo;{ev.quote}&rdquo;
        </button>
      )}
    </li>
  );
}

/**
 * Backend-integrated 3-pane Financial Document Evidence Workspace:
 *  Left: upload, search/filters, document list
 *  Center: extracted page preview & evidence highlight + evidence retrieval search
 *  Right: structured facts (confirm/correct/reject) & reconciliation findings
 */
export function DocumentsWorkspace({ enabled }: { enabled: boolean }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [activePage, setActivePage] = useState(1);
  const [highlightQuote, setHighlightQuote] = useState<string | null>(null);
  const [retrieveQuery, setRetrieveQuery] = useState("");
  const [retrieveHits, setRetrieveHits] = useState<RetrievalHit[]>([]);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);

  const config = useDocumentsConfig(enabled);
  const docsQuery = useDocumentsList({ q: search || undefined, doc_type: typeFilter || undefined }, enabled);
  const detailQuery = useDocumentDetail(selectedId, enabled);
  const findingsQuery = useReconciliationFindings(enabled);
  const uploadMut = useUploadDocument();
  const actionMut = useDocumentAction();
  const reviewMut = useReviewFact(selectedId ?? "");
  const resolveMut = useResolveFinding();
  const retrieveMut = useRetrieveEvidence();

  const docs = docsQuery.data ?? [];
  const detail = detailQuery.data;
  const page = detail?.pages.find((p) => p.page_number === activePage) ?? detail?.pages[0];
  const uploadsEnabled = config.data?.real_uploads_enabled ?? false;

  const handleUpload = async (files: FileList | null) => {
    if (!files?.length) return;
    setUploadError(null);
    setUploadNotice(null);
    for (const file of Array.from(files)) {
      try {
        const res = await uploadMut.mutateAsync(file);
        setSelectedId(res.document.id);
        setUploadNotice(res.duplicate_detected ? `Duplicate detected: ${res.message}` : res.message);
      } catch (err) {
        setUploadError(err instanceof Error ? err.message : "Upload failed.");
      }
    }
    if (fileRef.current) fileRef.current.value = "";
  };

  const handleRetrieve = async () => {
    if (!retrieveQuery.trim()) return;
    const hits = await retrieveMut.mutateAsync({ query: retrieveQuery.trim(), top_k: 5 });
    setRetrieveHits(hits);
  };

  if (!enabled) return null;

  return (
    <div className="space-y-4">
      {/* Honest runtime capability banner */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-border bg-card px-4 py-2.5 text-[11px] text-ink-2">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-amber-500" />
          <span>
            {uploadsEnabled
              ? "Encrypted backend vault active."
              : "Real uploads are disabled by server config (DOCS_REAL_UPLOADS_ENABLED=false) until live DB/Redis & security CI checks pass."}
          </span>
        </div>
        <div className="num flex flex-wrap items-center gap-2 text-[10px] text-ink-3">
          <span>OCR: {config.data?.ocr_backend ?? "unknown"}</span>
          <span>·</span>
          <span>External LLM: {config.data?.external_llm_enabled ? "opt-in" : "disabled"}</span>
        </div>
      </div>

      {/* 3-pane desktop workspace */}
      <div className="grid gap-4 xl:grid-cols-[310px_1fr_360px]">
        {/* Pane 1: Upload + List */}
        <section className="glass-static flex flex-col gap-3 p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-bold uppercase tracking-wider text-ink-2">Evidence Vault</h2>
            <button
              type="button"
              onClick={() => void docsQuery.refetch()}
              aria-label="Refresh documents"
              className="rounded-lg p-1.5 text-ink-3 hover:bg-surface hover:text-ink-1"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="rounded-xl border border-dashed border-border-strong bg-surface/60 p-3 text-center">
            <Upload className="mx-auto h-4 w-4 text-emerald" />
            <input
              ref={fileRef}
              type="file"
              accept=".pdf,.csv,.txt,.md,.json"
              className="hidden"
              disabled={!uploadsEnabled || uploadMut.isPending}
              onChange={(e) => void handleUpload(e.target.files)}
            />
            <button
              type="button"
              disabled={!uploadsEnabled || uploadMut.isPending}
              onClick={() => fileRef.current?.click()}
              className="btn-primary mt-2 w-full py-1.5 text-xs disabled:opacity-50"
            >
              {uploadMut.isPending ? "Uploading…" : uploadsEnabled ? "Upload Document" : "Uploads Disabled"}
            </button>
            <p className="mt-1 text-[10px] text-ink-4">PDF ≤10 MB · CSV/TXT/MD/JSON ≤2 MB</p>
          </div>

          {uploadError && <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 p-2 text-[11px] text-danger">{uploadError}</p>}
          {uploadNotice && <p className="rounded-lg border border-emerald/30 bg-emerald/10 p-2 text-[11px] text-emerald">{uploadNotice}</p>}

          <div className="flex gap-1.5">
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter filename…"
              className="field py-1.5 text-xs"
            />
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              aria-label="Filter document type"
              className="field w-28 py-1.5 text-[11px]"
            >
              {DOC_TYPES.map((t) => (
                <option key={t || "all"} value={t}>
                  {t ? t.replace(/_/g, " ") : "All types"}
                </option>
              ))}
            </select>
          </div>

          {docsQuery.isPending ? (
            <div className="flex items-center justify-center py-8 text-xs text-ink-3">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Loading…
            </div>
          ) : docsQuery.isError ? (
            <p className="rounded-xl border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
              Could not reach document API.
            </p>
          ) : docs.length === 0 ? (
            <p className="rounded-xl border border-border bg-surface/40 px-3 py-6 text-center text-xs text-ink-3">
              No backend documents stored yet.
            </p>
          ) : (
            <ul className="max-h-[480px] space-y-2 overflow-y-auto pr-0.5">
              {docs.map((d) => (
                <li key={d.id}>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedId(d.id);
                      setActivePage(1);
                      setHighlightQuote(null);
                    }}
                    className={clsx(
                      "w-full rounded-xl border p-2.5 text-left transition-colors",
                      selectedId === d.id
                        ? "border-emerald/50 bg-emerald/10"
                        : "border-border bg-surface/40 hover:border-border-strong"
                    )}
                  >
                    <div className="flex items-center gap-2">
                      <FileText className="h-3.5 w-3.5 shrink-0 text-emerald" />
                      <span className="truncate text-xs font-semibold text-ink-1">{d.original_filename}</span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[9.5px]">
                      <span className={clsx("rounded border px-1.5 py-0.5 font-bold", STATUS_STYLE[d.status] ?? STATUS_STYLE.QUEUED)}>
                        {d.status}
                      </span>
                      <span className="text-ink-3">{d.doc_type}</span>
                      {d.financial_year && <span className="num text-ink-4">{d.financial_year}</span>}
                      {d.has_injection_warning && (
                        <span className="rounded border border-danger/40 bg-danger/10 px-1 font-bold text-danger">
                          INJECTION
                        </span>
                      )}
                      {d.duplicate_of_id && <span className="text-amber-500">DUP</span>}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Pane 2: Evidence Preview & Retrieval */}
        <section className="glass-static flex flex-col gap-3 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-xs font-bold uppercase tracking-wider text-ink-2">Evidence Preview</h2>
            {detail && (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => actionMut.mutate({ id: detail.id, action: "reprocess" })}
                  className="btn-ghost px-2.5 py-1 text-[11px]"
                >
                  Reprocess
                </button>
                <button
                  type="button"
                  onClick={() => {
                    actionMut.mutate({ id: detail.id, action: "delete" });
                    setSelectedId(null);
                  }}
                  aria-label="Delete document"
                  className="rounded-lg p-1.5 text-ink-3 hover:bg-danger/10 hover:text-danger"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>

          {!detail ? (
            <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-border bg-surface/40 px-4 py-12 text-center text-xs text-ink-3">
              Select a document to inspect extracted pages, tables, and linked evidence spans.
            </div>
          ) : (
            <div className="space-y-3">
              {detail.warnings.length > 0 && (
                <div className="space-y-1 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-[11px] text-amber-500">
                  {detail.warnings.map((w, i) => (
                    <p key={i} className="flex items-start gap-1.5">
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      <span>{w}</span>
                    </p>
                  ))}
                </div>
              )}

              {detail.pages.length > 1 && (
                <div className="flex flex-wrap gap-1">
                  {detail.pages.map((p) => (
                    <button
                      key={p.page_number}
                      type="button"
                      onClick={() => setActivePage(p.page_number)}
                      className={clsx(
                        "num rounded-lg border px-2.5 py-1 text-[11px] font-semibold",
                        activePage === p.page_number
                          ? "border-emerald/50 bg-emerald/10 text-emerald"
                          : "border-border bg-surface text-ink-3"
                      )}
                    >
                      Page {p.page_number}
                    </button>
                  ))}
                </div>
              )}

              <div className="max-h-[340px] overflow-y-auto rounded-xl border border-border bg-void p-3 font-mono text-[11px] leading-relaxed text-ink-2 whitespace-pre-wrap">
                {page ? (page.is_scanned ? "Scanned page detected — OCR engine unavailable in this runtime." : page.text || "No extractable text.") : "No pages stored yet."}
              </div>

              {highlightQuote && (
                <div className="rounded-xl border border-emerald/40 bg-emerald/10 p-2.5 text-[11px] text-ink-1">
                  <span className="font-semibold text-emerald">Selected evidence (p.{activePage}): </span>
                  &ldquo;{highlightQuote}&rdquo;
                </div>
              )}
            </div>
          )}

          {/* Evidence retrieval bar */}
          <div className="mt-auto border-t border-border pt-3">
            <label className="text-[10px] font-semibold uppercase tracking-wider text-ink-3">
              Search Evidence Chunks
            </label>
            <div className="mt-1 flex gap-2">
              <input
                value={retrieveQuery}
                onChange={(e) => setRetrieveQuery(e.target.value)}
                placeholder="e.g. TDS deducted, Section 80D..."
                className="field py-1.5 text-xs"
              />
              <button type="button" onClick={() => void handleRetrieve()} className="btn-secondary px-3 py-1.5 text-xs">
                <Search className="h-3.5 w-3.5" />
              </button>
            </div>
            {retrieveHits.length > 0 && (
              <ul className="mt-2 space-y-1.5">
                {retrieveHits.map((h) => (
                  <li key={h.chunk_id} className="rounded-lg border border-border bg-surface/60 p-2 text-[11px]">
                    <div className="flex items-center justify-between text-[10px] text-ink-3">
                      <span className="font-semibold text-ink-1">{h.doc_title} · p.{h.page_number}</span>
                      <span className="num">{h.retrieval_mode} · {Math.round(h.score * 100)}%</span>
                    </div>
                    <p className="mt-0.5 line-clamp-2 text-ink-2">{h.text}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        {/* Pane 3: Structured Facts & Reconciliation */}
        <section className="glass-static flex flex-col gap-4 p-4">
          <div>
            <h2 className="text-xs font-bold uppercase tracking-wider text-ink-2">
              Extracted Facts {detail ? `(${detail.facts.length})` : ""}
            </h2>
            {!detail || detail.facts.length === 0 ? (
              <p className="mt-2 rounded-xl border border-border bg-surface/40 p-3 text-xs text-ink-3">
                {detail ? "No structured facts extracted (missing values remain unknown)." : "Select a document to review facts."}
              </p>
            ) : (
              <ul className="mt-2 max-h-[280px] space-y-2 overflow-y-auto pr-0.5">
                {detail.facts.map((f) => (
                  <FactRow
                    key={f.id}
                    fact={f}
                    busy={reviewMut.isPending}
                    onSelectEvidence={(pg, q) => {
                      setActivePage(pg);
                      setHighlightQuote(q);
                    }}
                    onReview={(action, corrected_value) =>
                      reviewMut.mutate({ factId: f.id, action, corrected_value })
                    }
                  />
                ))}
              </ul>
            )}
          </div>

          <div className="border-t border-border pt-3">
            <h2 className="text-xs font-bold uppercase tracking-wider text-ink-2">Reconciliation Findings</h2>
            {(findingsQuery.data ?? []).length === 0 ? (
              <p className="mt-2 text-xs text-ink-3">No open reconciliation findings.</p>
            ) : (
              <ul className="mt-2 max-h-[220px] space-y-2 overflow-y-auto pr-0.5">
                {(findingsQuery.data ?? []).map((fd) => (
                  <li key={fd.id} className="rounded-xl border border-border bg-surface/50 p-2.5 text-[11px]">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-ink-1">{fd.finding_type.replace(/_/g, " ")}</span>
                      <span className={clsx(
                        "rounded border px-1.5 py-0.5 text-[9px] font-bold uppercase",
                        fd.severity === "high" || fd.severity === "critical"
                          ? "border-danger/30 bg-danger/10 text-danger"
                          : fd.severity === "warning"
                          ? "border-amber-500/30 bg-amber-500/10 text-amber-500"
                          : "border-emerald/30 bg-emerald/10 text-emerald"
                      )}>
                        {fd.severity}
                      </span>
                    </div>
                    <p className="mt-1 text-ink-2">{fd.explanation}</p>
                    {fd.resolution_status === "open" && (
                      <div className="mt-2 flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => resolveMut.mutate({ id: fd.id, resolution_status: "resolved" })}
                          className="btn-ghost px-2 py-0.5 text-[10px]"
                        >
                          Resolve
                        </button>
                        <button
                          type="button"
                          onClick={() => resolveMut.mutate({ id: fd.id, resolution_status: "dismissed" })}
                          className="btn-ghost px-2 py-0.5 text-[10px]"
                        >
                          Dismiss
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
