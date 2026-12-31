import clsx from "clsx";
import {
  AlertCircle,
  ArrowUp,
  BookOpen,
  CheckCircle2,
  MessageSquarePlus,
  ShieldAlert,
  Sparkles,
  Square,
  ThumbsDown,
  ThumbsUp,
  Trash2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
  cancelAgentRun,
  createAgentConversation,
  deleteAgentConversation,
  listAgentConversations,
  streamUnifiedAgent,
  submitAgentFeedback,
  type AgentConversationSummary,
  type AgentResponse,
} from "@/lib/agentApi";
import type { Transaction } from "@/types";

interface Props {
  isGuest: boolean;
  transactions: Transaction[];
  onOpenCompactDrawer?: () => void;
}

interface WorkspaceTurn {
  id: string;
  role: "user" | "assistant";
  text: string;
  response?: AgentResponse;
  error?: boolean;
  isDemoNote?: boolean;
}

const STARTERS = [
  "Total spending this month",
  "Compare Old vs New tax regime for FY 2025-26",
  "Check my budget status and overruns",
  "Show my flagged transactions and explain risk",
  "Calculate EMI for ₹10,00,000 at 9% for 60 months",
];

const FY_OPTIONS = ["FY 2025-26", "FY 2024-25", "FY 2026-27"];

/**
 * Dedicated full-width AI Intelligence workspace (#/intelligence).
 * Uses the real unified agent SSE API when authenticated; clearly labels
 * Guest Demo Mode as synthetic/local — never disguises scripted output as live AI.
 */
export function AIIntelligenceView({ isGuest, onOpenCompactDrawer }: Props) {
  const [conversations, setConversations] = useState<AgentConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [activeFy, setActiveFy] = useState("FY 2025-26");
  const [turns, setTurns] = useState<WorkspaceTurn[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [statusNote, setStatusNote] = useState<string | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [convError, setConvError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (isGuest) return;
    let alive = true;
    listAgentConversations()
      .then((items) => {
        if (alive) {
          setConversations(items);
          setConvError(null);
        }
      })
      .catch(() => {
        if (alive) setConvError("Conversation history unavailable (backend/database offline).");
      });
    return () => {
      alive = false;
    };
  }, [isGuest]);

  async function handleNewConversation() {
    setTurns([]);
    setStatusNote(null);
    if (isGuest) {
      setActiveConvId(null);
      return;
    }
    try {
      const c = await createAgentConversation(`Analysis (${activeFy})`);
      setConversations((prev) => [c, ...prev]);
      setActiveConvId(c.id);
      setConvError(null);
    } catch {
      setConvError("Could not create conversation — backend unavailable.");
    }
  }

  async function handleDeleteConversation(id: string) {
    try {
      await deleteAgentConversation(id);
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (activeConvId === id) {
        setActiveConvId(null);
        setTurns([]);
      }
    } catch {
      setConvError("Could not delete conversation.");
    }
  }

  async function handleSend(promptText?: string) {
    const q = (promptText ?? input).trim();
    if (!q || streaming) return;
    setInput("");
    setStatusNote(null);
    setTurns((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", text: q }]);

    if (isGuest) {
      setTurns((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          isDemoNote: true,
          text:
            "Guest Demo Mode is isolated from the live backend and private financial records. " +
            "Sign in (when PostgreSQL/Redis and GROQ_API_KEY are configured) to execute the real 44-tool unified agent over SSE.",
        },
      ]);
      return;
    }

    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setStreaming(true);
    setStatusNote("Connecting to unified agent…");
    try {
      const resp = await streamUnifiedAgent({
        message: q,
        conversationId: activeConvId,
        activeFy,
        signal: ctrl.signal,
        onEvent: (ev) => {
          setActiveRunId(ev.run_id);
          if (ev.event === "tool_started") {
            setStatusNote(`Running tool: ${String(ev.data.tool_name ?? "tool")}…`);
          } else if (ev.event === "status") {
            setStatusNote(String(ev.data.message ?? "Processing…"));
          }
        },
      });
      if (resp) {
        setTurns((prev) => [
          ...prev,
          { id: resp.run_id, role: "assistant", text: resp.reply, response: resp, error: resp.status === "failed" || resp.status === "unavailable" },
        ]);
      } else {
        setTurns((prev) => [
          ...prev,
          { id: `e-${Date.now()}`, role: "assistant", text: "No terminal response received from the agent stream.", error: true },
        ]);
      }
    } catch (err) {
      const aborted = err instanceof DOMException && err.name === "AbortError";
      setTurns((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: "assistant",
          text: aborted
            ? "Generation stopped by user."
            : "Unified agent is currently unavailable. Check backend connectivity and AGENT_V2_PRIVATE_DATA_ENABLED.",
          error: !aborted,
        },
      ]);
    } finally {
      setStreaming(false);
      setStatusNote(null);
      setActiveRunId(null);
      abortRef.current = null;
    }
  }

  function handleStop() {
    abortRef.current?.abort();
    if (activeRunId && !isGuest) {
      void cancelAgentRun(activeRunId).catch(() => {});
    }
  }

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-ink-1">AI Financial Intelligence</h1>
          <p className="mt-0.5 text-xs text-ink-3">
            Evidence-grounded unified agent (44 typed read-only tools) ·{" "}
            <span className="font-medium text-ink-2">
              {isGuest ? "Synthetic Guest Mode (No Live LLM Calls)" : "Authenticated Backend Stream"}
            </span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="ai-fy-select" className="text-[11px] font-semibold uppercase tracking-wide text-ink-3">
            Tax Year
          </label>
          <select
            id="ai-fy-select"
            value={activeFy}
            onChange={(e) => setActiveFy(e.target.value)}
            className="rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-ink-1"
          >
            {FY_OPTIONS.map((fy) => (
              <option key={fy} value={fy}>
                {fy === "FY 2026-27" ? `${fy} (requires review)` : fy}
              </option>
            ))}
          </select>
          {onOpenCompactDrawer && (
            <button type="button" onClick={onOpenCompactDrawer} className="btn-secondary py-1.5 text-[11px]">
              Open Drawer
            </button>
          )}
        </div>
      </header>

      <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
        {/* Conversation sidebar */}
        <aside aria-label="Conversations" className="flex flex-col gap-3 rounded-2xl border border-border bg-card p-3.5 shadow-card">
          <button type="button" onClick={() => void handleNewConversation()} className="btn-forest w-full justify-center py-2 text-xs">
            <MessageSquarePlus className="h-3.5 w-3.5" />
            <span>New Analysis</span>
          </button>

          {isGuest ? (
            <p className="rounded-lg border border-border bg-surface p-3 text-[11px] leading-relaxed text-ink-3">
              Guest conversations stay local in memory and are cleared when you leave or switch accounts.
            </p>
          ) : convError ? (
            <p role="alert" className="rounded-lg border border-warn/30 bg-warn/10 p-3 text-[11px] text-warn">
              {convError}
            </p>
          ) : conversations.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border p-3 text-center text-[11px] text-ink-4">
              No saved conversations yet.
            </p>
          ) : (
            <ul className="space-y-1.5" aria-label="Saved conversations">
              {conversations.map((c) => (
                <li
                  key={c.id}
                  className={clsx(
                    "group flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-xs",
                    activeConvId === c.id
                      ? "border-emerald/40 bg-emerald/10 text-ink-1"
                      : "border-transparent bg-surface text-ink-2 hover:border-border"
                  )}
                >
                  <button
                    type="button"
                    onClick={() => setActiveConvId(c.id)}
                    className="min-w-0 flex-1 truncate text-left font-medium"
                  >
                    {c.title}
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete conversation ${c.title}`}
                    onClick={() => void handleDeleteConversation(c.id)}
                    className="rounded p-1 text-ink-4 hover:bg-danger/10 hover:text-danger"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>

        {/* Main workspace canvas */}
        <section
          aria-label="Financial analysis conversation"
          className="flex min-h-[520px] flex-col rounded-2xl border border-border bg-card shadow-card"
        >
          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {turns.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center py-10 text-center">
                <span className="mb-3 flex h-10 w-10 items-center justify-center rounded-full border border-emerald/25 bg-mint-soft text-forest dark:bg-emerald/15 dark:text-emerald">
                  <Sparkles className="h-5 w-5" />
                </span>
                <h2 className="text-sm font-semibold text-ink-1">Ask an evidence-backed financial question</h2>
                <p className="mt-1 max-w-md text-xs text-ink-3">
                  Numerical calculations execute deterministically in Python/SQL; tool activity, citations, and verification checks remain visible.
                </p>
                <div className="mt-5 flex max-w-xl flex-wrap justify-center gap-2">
                  {STARTERS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => void handleSend(s)}
                      className="rounded-full border border-border bg-surface px-3 py-1.5 text-[11px] font-medium text-ink-2 transition-colors hover:border-border-strong hover:text-ink-1"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              turns.map((turn) => (
                <article
                  key={turn.id}
                  className={clsx(
                    "rounded-xl border p-4 text-xs leading-relaxed",
                    turn.role === "user"
                      ? "ml-auto max-w-[85%] border-forest/20 bg-forest/5 text-ink-1 dark:border-emerald/25 dark:bg-emerald/10"
                      : turn.error
                      ? "border-danger/30 bg-danger/10 text-danger"
                      : turn.isDemoNote
                      ? "border-warn/30 bg-warn/10 text-ink-1"
                      : "border-border bg-surface text-ink-1"
                  )}
                >
                  <div className="mb-1.5 flex items-center justify-between gap-2 text-[10px] font-semibold uppercase tracking-wide text-ink-3">
                    <span>{turn.role === "user" ? "You" : turn.isDemoNote ? "Demo Isolation Notice" : "Unified Agent"}</span>
                    {turn.response && (
                      <span className="num flex items-center gap-1.5">
                        {turn.response.verification.passed ? (
                          <CheckCircle2 className="h-3 w-3 text-emerald" />
                        ) : (
                          <ShieldAlert className="h-3 w-3 text-warn" />
                        )}
                        {turn.response.execution_mode} · {turn.response.status}
                      </span>
                    )}
                  </div>

                  <p className="whitespace-pre-wrap">{turn.text}</p>

                  {turn.response && turn.response.tables.length > 0 && (
                    <div className="mt-3 space-y-2">
                      {turn.response.tables.map((tbl, idx) => (
                        <div key={idx} className="overflow-x-auto rounded-lg border border-border bg-card">
                          <p className="border-b border-border px-3 py-1.5 text-[11px] font-semibold text-ink-2">{tbl.title}</p>
                          <table className="w-full text-left text-[11px]">
                            <thead>
                              <tr className="border-b border-border bg-surface text-ink-3">
                                {tbl.columns.map((col) => (
                                  <th key={col} className="px-3 py-1.5 font-semibold">{col}</th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {tbl.rows.map((row, ri) => (
                                <tr key={ri} className="border-b border-border-subtle last:border-0">
                                  {row.map((cell, ci) => (
                                    <td key={ci} className="num px-3 py-1.5 text-ink-1">{String(cell ?? "—")}</td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ))}
                    </div>
                  )}

                  {turn.response && turn.response.citations.length > 0 && (
                    <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-border pt-2">
                      <BookOpen className="h-3 w-3 text-ink-4" />
                      {turn.response.citations.map((c) => (
                        <span key={c.citation_id} className="rounded bg-card px-2 py-0.5 text-[10px] text-ink-2 border border-border">
                          {c.title}
                        </span>
                      ))}
                    </div>
                  )}

                  {turn.response && turn.response.missing_information.length > 0 && (
                    <div className="mt-2 flex items-start gap-1.5 rounded-lg border border-warn/30 bg-warn/10 px-2.5 py-2 text-[11px] text-warn">
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      <span>Missing info: {turn.response.missing_information.join(", ")}</span>
                    </div>
                  )}

                  {turn.response && !isGuest && (
                    <div className="mt-2 flex items-center gap-2 border-t border-border pt-2">
                      <button
                        type="button"
                        aria-label="Helpful response"
                        onClick={() => void submitAgentFeedback(turn.response!.run_id, "up").catch(() => {})}
                        className="rounded p-1 text-ink-4 hover:bg-emerald/10 hover:text-emerald"
                      >
                        <ThumbsUp className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        aria-label="Unhelpful response"
                        onClick={() => void submitAgentFeedback(turn.response!.run_id, "down").catch(() => {})}
                        className="rounded p-1 text-ink-4 hover:bg-danger/10 hover:text-danger"
                      >
                        <ThumbsDown className="h-3 w-3" />
                      </button>
                    </div>
                  )}
                </article>
              ))
            )}
            {statusNote && (
              <p role="status" aria-live="polite" className="text-[11px] font-medium text-ink-3">
                {statusNote}
              </p>
            )}
          </div>

          {/* Composer */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleSend();
            }}
            className="flex items-center gap-2 border-t border-border p-3"
          >
            <label htmlFor="ai-workspace-input" className="sr-only">
              Ask a financial question
            </label>
            <input
              id="ai-workspace-input"
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about spending, tax regimes, documents, loans, or risk…"
              className="field py-2 text-xs"
            />
            {streaming ? (
              <button type="button" onClick={handleStop} aria-label="Stop generation" className="btn-danger shrink-0 py-2">
                <Square className="h-3.5 w-3.5" />
                <span>Stop</span>
              </button>
            ) : (
              <button type="submit" disabled={!input.trim()} aria-label="Send question" className="btn-primary shrink-0 py-2">
                <ArrowUp className="h-3.5 w-3.5" />
                <span>Send</span>
              </button>
            )}
          </form>
        </section>
      </div>
    </div>
  );
}
