/** Typed client & SSE streaming helper for Phase 4 Unified Financial Agent (/api/agent/*). */
import { API_BASE, api, session } from "./api";

export interface AgentCitation {
  citation_id: string;
  domain: string;
  source_id: string;
  title: string;
  locator: string | null;
  excerpt: string | null;
  url: string | null;
  verification_status: string;
}

export interface AgentToolTrace {
  call_id: string;
  tool_name: string;
  ok: boolean;
  duration_ms: number;
  row_count: number;
  summary: string;
  error_code: string | null;
  error: string | null;
  arguments_preview: Record<string, string>;
  preview: { columns: string[]; rows: unknown[][] } | null;
}

export interface AgentTableSpec {
  title: string;
  columns: string[];
  rows: unknown[][];
}

export interface AgentVerification {
  passed: boolean;
  checks_run: string[];
  numeric_claims_checked: number;
  ungrounded_numbers: string[];
  invalid_citations: string[];
  conflicts_detected: string[];
  warnings: string[];
}

export interface AgentResponse {
  run_id: string;
  conversation_id: string | null;
  status:
    | "completed"
    | "partial"
    | "clarification_required"
    | "refused"
    | "failed"
    | "cancelled"
    | "unavailable";
  execution_mode: "fast_path" | "standard" | "complex_workflow";
  intents: string[];
  reply: string;
  citations: AgentCitation[];
  warnings: string[];
  missing_information: string[];
  tables: AgentTableSpec[];
  suggested_follow_ups: string[];
  tool_trace: AgentToolTrace[];
  verification: AgentVerification;
  metrics: Record<string, unknown>;
}

export interface AgentConversationSummary {
  id: string;
  title: string;
  active_financial_year: string | null;
  message_count: number;
  last_tool_summary: string | null;
  updated_at: string;
}

export interface SSEEventPayload {
  run_id: string;
  seq: number;
  event: string;
  ts: string;
  data: Record<string, unknown>;
}

export async function listAgentConversations(): Promise<AgentConversationSummary[]> {
  const res = await api<{ items: AgentConversationSummary[] }>("/api/agent/conversations");
  return res.items;
}

export async function createAgentConversation(title = "New Financial Analysis"): Promise<AgentConversationSummary> {
  return api<AgentConversationSummary>("/api/agent/conversations", {
    method: "POST",
    json: { title },
  });
}

export async function deleteAgentConversation(convId: string): Promise<void> {
  await api(`/api/agent/conversations/${encodeURIComponent(convId)}`, { method: "DELETE" });
}

export async function cancelAgentRun(runId: string): Promise<void> {
  await api(`/api/agent/cancel/${encodeURIComponent(runId)}`, { method: "POST" });
}

export async function submitAgentFeedback(runId: string, rating: "up" | "down"): Promise<void> {
  await api("/api/agent/feedback", { method: "POST", json: { run_id: runId, rating } });
}

export async function streamUnifiedAgent(params: {
  message: string;
  conversationId?: string | null;
  activeFy?: string | null;
  signal: AbortSignal;
  onEvent: (ev: SSEEventPayload) => void;
}): Promise<AgentResponse | null> {
  const token = session.token;
  const res = await fetch(`${API_BASE}/api/agent/stream`, {
    method: "POST",
    credentials: "include",
    signal: params.signal,
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      message: params.message,
      conversation_id: params.conversationId ?? null,
      active_financial_year: params.activeFy ?? null,
    }),
  });

  if (!res.ok || !res.body) {
    const detail = await res.text().catch(() => "Stream unavailable");
    throw new Error(`Agent stream error (${res.status}): ${detail.slice(0, 180)}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalResponse: AgentResponse | null = null;
  let lastSeq = 0;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      const dataLine = frame
        .split("\n")
        .find((ln) => ln.startsWith("data:"));
      if (!dataLine) continue;
      try {
        const parsed = JSON.parse(dataLine.slice(5).trim()) as SSEEventPayload;
        if (parsed.seq <= lastSeq) continue; // ignore duplicate events on reconnect
        lastSeq = parsed.seq;
        params.onEvent(parsed);
        if (parsed.event === "response_completed" && parsed.data && "run_id" in parsed.data) {
          finalResponse = parsed.data as unknown as AgentResponse;
        }
      } catch {
        // ignore malformed SSE frame
      }
    }
  }
  return finalResponse;
}
