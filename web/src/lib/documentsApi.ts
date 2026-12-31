/** Typed client & React Query hooks for Phase 2 backend Document Intelligence (/api/documents/*). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { API_BASE, api, session } from "./api";

export type DocStatus =
  | "UPLOADED"
  | "QUEUED"
  | "PROCESSING"
  | "REVIEW_REQUIRED"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export interface DocumentsConfig {
  real_uploads_enabled: boolean;
  ocr_backend: string;
  external_llm_enabled: boolean;
  max_pdf_bytes: number;
  allowed_extensions: string[];
}

export interface DocumentSummary {
  id: string;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  page_count: number;
  doc_type: string;
  classification_confidence: number;
  needs_type_confirmation: boolean;
  financial_year: string | null;
  status: DocStatus;
  ocr_status: string;
  is_synthetic_demo: boolean;
  has_injection_warning: boolean;
  duplicate_of_id: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface FactEvidence {
  id: string;
  page_number: number;
  quote: string;
  table_row: number | null;
  table_col: number | null;
}

export interface ExtractedFact {
  id: string;
  document_id: string;
  version_id: string;
  doc_type: string;
  financial_year: string | null;
  field_key: string;
  raw_value: string;
  normalized_amount: number | null;
  normalized_amount_paise: number | null;
  normalized_text: string | null;
  normalized_date: string | null;
  currency: string | null;
  extraction_method: string;
  parser_version: string;
  validation_status: string;
  validation_note: string | null;
  confirmation_status: string;
  user_corrected_value: string | null;
  confidence: number;
  evidence: FactEvidence[];
}

export interface ReconciliationFinding {
  id: string;
  finding_type: string;
  severity: "info" | "warning" | "high" | "critical";
  field_key: string | null;
  financial_year: string | null;
  computed_difference: number | null;
  currency: string | null;
  explanation: string;
  suggested_action: string;
  resolution_status: "open" | "resolved" | "dismissed";
  referenced_fact_ids: string[];
  referenced_doc_ids: string[];
  evidence_quotes: string[];
  created_at: string;
}

export interface DocumentPage {
  page_number: number;
  text: string;
  tables: Array<{ page_number: number; headers: string[]; rows: string[][]; raw_text: string }>;
  has_images: boolean;
  rotation_degrees: number;
  is_scanned: boolean;
}

export interface DocumentDetail extends DocumentSummary {
  sha256_hash: string;
  parser_used: string | null;
  parser_version: string | null;
  warnings: string[];
  pages: DocumentPage[];
  facts: ExtractedFact[];
  findings: ReconciliationFinding[];
}

export interface RetrievalHit {
  chunk_id: string;
  document_id: string;
  doc_title: string;
  doc_type: string;
  financial_year: string | null;
  page_number: number;
  section_type: string;
  text: string;
  score: number;
  retrieval_mode: string;
  has_injection_warning: boolean;
}

export const docQk = {
  config: ["documents", "config"] as const,
  list: (filters?: { q?: string; doc_type?: string; financial_year?: string }) =>
    ["documents", "list", filters ?? {}] as const,
  detail: (id: string | null) => ["documents", "detail", id] as const,
  reconciliation: ["documents", "reconciliation"] as const,
};

export const useDocumentsConfig = (enabled: boolean) =>
  useQuery({
    queryKey: docQk.config,
    queryFn: ({ signal }) => api<DocumentsConfig>("/api/documents/config", { signal }),
    enabled,
    staleTime: 60_000,
    retry: false,
  });

export const useDocumentsList = (
  filters: { q?: string; doc_type?: string; financial_year?: string },
  enabled: boolean
) =>
  useQuery({
    queryKey: docQk.list(filters),
    queryFn: ({ signal }) => {
      const params = new URLSearchParams();
      if (filters.q) params.set("q", filters.q);
      if (filters.doc_type) params.set("doc_type", filters.doc_type);
      if (filters.financial_year) params.set("financial_year", filters.financial_year);
      const qs = params.toString();
      return api<DocumentSummary[]>(`/api/documents${qs ? `?${qs}` : ""}`, { signal });
    },
    enabled,
    retry: false,
  });

export const useDocumentDetail = (id: string | null, enabled: boolean) =>
  useQuery({
    queryKey: docQk.detail(id),
    queryFn: ({ signal }) => api<DocumentDetail>(`/api/documents/${encodeURIComponent(id!)}`, { signal }),
    enabled: enabled && Boolean(id),
    refetchInterval: (q) => {
      const st = q.state.data?.status;
      return st === "QUEUED" || st === "PROCESSING" || st === "UPLOADED" ? 3_000 : false;
    },
    retry: false,
  });

export const useReconciliationFindings = (enabled: boolean) =>
  useQuery({
    queryKey: docQk.reconciliation,
    queryFn: ({ signal }) => api<ReconciliationFinding[]>("/api/documents/reconciliation", { signal }),
    enabled,
    retry: false,
  });

export function useUploadDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      const headers: Record<string, string> = {};
      if (session.token) headers.Authorization = `Bearer ${session.token}`;
      const res = await fetch(`${API_BASE}/api/documents/upload`, {
        method: "POST",
        headers,
        body: fd,
        credentials: "include",
      });
      if (!res.ok) {
        const body = (await res.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(body?.detail ?? `Upload failed (${res.status})`);
      }
      return (await res.json()) as {
        document: DocumentSummary;
        duplicate_detected: boolean;
        queued: boolean;
        message: string;
      };
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["documents"] });
    },
  });
}

export function useReviewFact(documentId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { factId: string; action: "confirm" | "correct" | "reject"; corrected_value?: string }) =>
      api<ExtractedFact>(`/api/documents/${encodeURIComponent(documentId)}/facts/${encodeURIComponent(payload.factId)}/review`, {
        method: "POST",
        json: { action: payload.action, corrected_value: payload.corrected_value },
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: docQk.detail(documentId) });
      void qc.invalidateQueries({ queryKey: docQk.reconciliation });
    },
  });
}

export function useDocumentAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (p: { id: string; action: "reprocess" | "cancel" | "delete" }) =>
      p.action === "delete"
        ? api(`/api/documents/${encodeURIComponent(p.id)}`, { method: "DELETE" })
        : api(`/api/documents/${encodeURIComponent(p.id)}/${p.action}`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["documents"] }),
  });
}

export function useResolveFinding() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (p: { id: string; resolution_status: "open" | "resolved" | "dismissed" }) =>
      api<ReconciliationFinding>(`/api/documents/reconciliation/${encodeURIComponent(p.id)}`, {
        method: "POST",
        json: { resolution_status: p.resolution_status },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: docQk.reconciliation }),
  });
}

export function useRetrieveEvidence() {
  return useMutation({
    mutationFn: (p: { query: string; doc_type?: string; financial_year?: string; top_k?: number }) =>
      api<RetrievalHit[]>("/api/documents/retrieve", { method: "POST", json: p }),
  });
}
