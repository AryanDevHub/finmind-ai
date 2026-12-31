import clsx from "clsx";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  ArrowUp,
  BookOpen,
  CheckCircle2,
  MessageSquarePlus,
  PanelRightClose,
  PanelRightOpen,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Square,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { useTypewriter } from "@/hooks/useTypewriter";
import {
  cancelAgentRun,
  createAgentConversation,
  deleteAgentConversation,
  listAgentConversations,
  streamUnifiedAgent,
  submitAgentFeedback,
  type AgentCitation,
  type AgentConversationSummary,
  type AgentResponse,
  type AgentTableSpec,
} from "@/lib/agentApi";
import { answerCaAdvisor, isCaOrTaxQuery } from "@/lib/caAdvisor";
import { api, ApiError } from "@/lib/api";
import { drawerTransition } from "@/lib/motion";
import type { ChatMessage, ChatResponse, ToolStep, Transaction } from "@/types";
import { ToolCallCard } from "./ToolCallCard";

const SUGGESTIONS = [
  "Total spending this month",
  "Compare Old vs New tax regime for FY 2025-26",
  "Explain Sec 87A rebate marginal relief",
  "Check my budget status",
  "Show my flagged transactions",
];

let seq = 0;
const uid = () => `m${Date.now()}-${seq++}`;

/** **bold** and `code` -> styled inline elements; everything else stays plain text. */
function inline(text: string): ReactNode[] {
  return text
    .split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
    .map((p, i) => {
      if (p.startsWith("**") && p.endsWith("**")) {
        return (
          <strong key={i} className="font-semibold text-ink-1">
            {p.slice(2, -2)}
          </strong>
        );
      }
      if (p.startsWith("`") && p.endsWith("`")) {
        return (
          <code
            key={i}
            className="num rounded-md border border-border bg-card px-1.5 py-0.5 text-[11px] font-medium text-emerald"
          >
            {p.slice(1, -1)}
          </code>
        );
      }
      return <span key={i}>{p}</span>;
    });
}

/** Executive Markdown block renderer: headings, clean tabular-nums tables, citations, and lists (never raw HTML). */
function RichMarkdown({ text }: { text: string }) {
  const lines = text.split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i] ?? "";
    const trimmed = line.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // Markdown Table
    if (trimmed.startsWith("|") && i + 1 < lines.length && /^\s*\|?[\s:-]+\|/.test(lines[i + 1] ?? "")) {
      const parseCells = (row: string) =>
        row
          .trim()
          .replace(/^\|/, "")
          .replace(/\|$/, "")
          .split("|")
          .map((c) => c.trim());

      const headers = parseCells(trimmed);
      i += 2; // skip header + separator
      const rows: string[][] = [];
      while (i < lines.length && (lines[i] ?? "").trim().startsWith("|")) {
        rows.push(parseCells(lines[i]!));
        i++;
      }

      blocks.push(
        <div key={`tbl-${i}`} className="my-2 overflow-x-auto rounded-xl border border-border bg-card">
          <table className="w-full border-collapse text-left text-[11px]">
            <thead>
              <tr className="border-b border-border bg-surface/80 text-[10px] font-semibold uppercase tracking-wider text-ink-3">
                {headers.map((h, idx) => (
                  <th key={idx} className="px-2.5 py-1.5">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border/70">
              {rows.map((r, rIdx) => (
                <tr key={rIdx} className="hover:bg-surface/40">
                  {r.map((cell, cIdx) => (
                    <td key={cIdx} className={clsx("px-2.5 py-1.5 text-ink-2", cIdx > 0 && "num")}>
                      {inline(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Heading ###
    if (trimmed.startsWith("### ")) {
      blocks.push(
        <h4 key={`h-${i}`} className="mt-1.5 mb-1 text-[12px] font-bold tracking-tight text-ink-1 first:mt-0">
          {inline(trimmed.slice(4))}
        </h4>
      );
      i++;
      continue;
    }

    // Blockquote / Citation >
    if (trimmed.startsWith("> ")) {
      const quoteLines: string[] = [];
      while (i < lines.length && (lines[i] ?? "").trim().startsWith("> ")) {
        quoteLines.push((lines[i] ?? "").trim().slice(2));
        i++;
      }
      blocks.push(
        <blockquote
          key={`q-${i}`}
          className="my-1.5 rounded-r-xl border-l-2 border-emerald bg-card/70 px-3 py-1.5 text-[11px] text-ink-2"
        >
          {quoteLines.map((ql, idx) => (
            <p key={idx}>{inline(ql)}</p>
          ))}
        </blockquote>
      );
      continue;
    }

    // Bullet list
    if (/^[-•*]\s+/.test(trimmed)) {
      const listItems: string[] = [];
      while (i < lines.length && /^[-•*]\s+/.test((lines[i] ?? "").trim())) {
        listItems.push((lines[i] ?? "").trim().replace(/^[-•*]\s+/, ""));
        i++;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="my-1 space-y-1 pl-3.5 text-xs text-ink-2 list-disc marker:text-emerald">
          {listItems.map((li, idx) => (
            <li key={idx}>{inline(li)}</li>
          ))}
        </ul>
      );
      continue;
    }

    // Plain paragraph
    blocks.push(
      <p key={`p-${i}`} className="text-xs leading-relaxed text-ink-1">
        {inline(line)}
      </p>
    );
    i++;
  }

  return <div className="space-y-1.5">{blocks}</div>;
}

function Thinking() {
  return (
    <div className="inline-flex items-center gap-1.5 rounded-2xl rounded-bl-sm border border-border bg-surface px-3.5 py-2.5" role="status" aria-label="Advisor is thinking">
      {[0, 1, 2].map((i) => (
        <motion.span
          key={i}
          className="h-1.5 w-1.5 rounded-full bg-emerald"
          animate={{ opacity: [0.3, 1, 0.3], scale: [0.85, 1.2, 0.85] }}
          transition={{ duration: 1, repeat: Infinity, delay: i * 0.16 }}
        />
      ))}
      <span className="ml-1.5 text-[11px] font-medium text-ink-3">Querying ledger…</span>
    </div>
  );
}

function AssistantMessage({
  msg,
  onAnimated,
  onInspectSql,
}: {
  msg: ChatMessage;
  onAnimated: (id: string) => void;
  onInspectSql?: (step: ToolStep) => void;
}) {
  const steps = msg.steps ?? [];
  const reduce = useReducedMotion();
  const [revealed, setRevealed] = useState(msg.animate && !reduce ? 0 : steps.length);

  useEffect(() => {
    if (!msg.animate || revealed >= steps.length) return;
    const t = setTimeout(() => setRevealed((r) => r + 1), 450);
    return () => clearTimeout(t);
  }, [msg.animate, revealed, steps.length]);

  const ready = revealed >= steps.length;
  const { shown, done } = useTypewriter(msg.content, !!msg.animate && ready);
  useEffect(() => {
    if (msg.animate && ready && done) onAnimated(msg.id);
  }, [msg.animate, ready, done, msg.id, onAnimated]);

  return (
    <div className="flex items-end gap-2">
      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-emerald/25 bg-mint-soft text-forest dark:bg-emerald/15 dark:text-emerald">
        <Sparkles className="h-3.5 w-3.5" />
      </span>
      <div className="min-w-0 flex-1 space-y-2">
        {steps.slice(0, Math.min(revealed + 1, steps.length)).map((s, i) => (
          <ToolCallCard key={i} step={s} running={i === revealed} onInspect={onInspectSql} />
        ))}
        {ready && (
          <div
            className={clsx(
              "max-w-[95%] rounded-2xl rounded-bl-sm border px-3.5 py-2.5 text-xs leading-relaxed",
              msg.error
                ? "border-danger/30 bg-danger/10 text-danger"
                : "border-border bg-surface text-ink-1"
            )}
          >
            <RichMarkdown text={shown} />
            {!done && <span aria-hidden className="ml-0.5 inline-block h-[1em] w-[2px] translate-y-[2px] bg-emerald animate-pulse" />}
          </div>
        )}
      </div>
    </div>
  );
}

interface ExtendedMsg extends ChatMessage {
  runId?: string;
  mode?: string;
  status?: string;
  citations?: AgentCitation[];
  tables?: AgentTableSpec[];
  warnings?: string[];
  followUps?: string[];
  verified?: boolean;
  feedback?: "up" | "down";
}

interface Props {
  open: boolean;
  docked: boolean;
  onClose: () => void;
  onToggleDock: () => void;
  onInspectSql?: (step: ToolStep) => void;
  transactions?: Transaction[];
  userId?: string;
  isGuest?: boolean;
}

/** Unified Financial AI Workspace Drawer (SSE streaming backend agent for auth users; isolated demo for guests). */
export function AIChatDrawer({ open, docked, onClose, onToggleDock, onInspectSql, transactions: txs = [], userId, isGuest = false }: Props) {
  const [messages, setMessages] = useState<ExtendedMsg[]>([]);
  const [conversations, setConversations] = useState<AgentConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [showConvs, setShowConvs] = useState(false);
  const [liveStatus, setLiveStatus] = useState<string>("");
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [lastPrompt, setLastPrompt] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const stick = useRef(true);

  useEffect(() => {
    // Clear sensitive chat state on account switch / logout
    setMessages([]);
    setConversations([]);
    setActiveConvId(null);
    setLiveStatus("");
    if (open && !isGuest && userId) {
      void listAgentConversations().then(setConversations).catch(() => {});
    }
  }, [userId, isGuest, open]);

  useEffect(() => {
    const el = inner.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      if (stick.current) scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [open]);

  useEffect(() => {
    if (open) setTimeout(() => area.current?.focus(), 200);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const esc = (e: globalThis.KeyboardEvent) => e.key === "Escape" && !docked && onClose();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open, docked, onClose]);

  const stopGeneration = () => {
    abortRef.current?.abort();
    if (activeRunId && !isGuest) {
      void cancelAgentRun(activeRunId).catch(() => {});
    }
    setSending(false);
    setLiveStatus("Cancelled");
  };

  const handleNewConversation = async () => {
    setMessages([]);
    setActiveConvId(null);
    setLiveStatus("");
    if (!isGuest) {
      try {
        const c = await createAgentConversation("New Financial Analysis");
        setActiveConvId(c.id);
        setConversations((prev) => [c, ...prev]);
      } catch {
        // leave null if offline
      }
    }
  };

  const handleDeleteConversation = async (id: string) => {
    if (isGuest) return;
    try {
      await deleteAgentConversation(id);
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (activeConvId === id) {
        setActiveConvId(null);
        setMessages([]);
      }
    } catch {
      // ignore
    }
  };

  const send = async (text: string) => {
    const q = text.trim();
    if (!q || sending) return;
    const pendingId = uid();
    setLastPrompt(q);
    stick.current = true;
    setMessages((ms) => [
      ...ms,
      { id: uid(), role: "user", content: q },
      { id: pendingId, role: "assistant", content: "", pending: true },
    ]);
    setInput("");
    setSending(true);
    setLiveStatus("Routing request…");

    // Guest Demo Mode stays strictly isolated (never sends data to authenticated backend agent)
    if (isGuest) {
      try {
        const res = isCaOrTaxQuery(q)
          ? answerCaAdvisor(q, txs, { userId, isGuest: true })
          : await api<ChatResponse>("/chat", {
              method: "POST",
              json: { message: q, chat_history: [] },
              timeoutMs: 60_000,
            });
        setMessages((ms) =>
          ms.map((m) =>
            m.id === pendingId
              ? { id: pendingId, role: "assistant", content: res.reply, steps: res.tool_trace, animate: true, mode: "guest_demo" }
              : m
          )
        );
      } catch (e) {
        const msg = e instanceof ApiError ? e.detail : "Guest demo error.";
        setMessages((ms) => ms.map((m) => (m.id === pendingId ? { id: pendingId, role: "assistant", content: msg, error: true } : m)));
      } finally {
        setSending(false);
        setLiveStatus("");
      }
      return;
    }

    // Authenticated mode: STRICTLY unified backend agent via SSE (no mock browser CA routing!)
    const ac = new AbortController();
    abortRef.current = ac;
    let finalRes: AgentResponse | null = null;
    try {
      finalRes = await streamUnifiedAgent({
        message: q,
        conversationId: activeConvId,
        signal: ac.signal,
        onEvent: (ev) => {
          setActiveRunId(ev.run_id);
          if (ev.event === "tool_started") {
            setLiveStatus(`Running ${String(ev.data.tool_name ?? "tool")}…`);
          } else if (ev.event === "tool_completed") {
            setLiveStatus(`Verified ${String(ev.data.tool_name ?? "tool")} (${String(ev.data.row_count ?? 0)} rows)`);
          } else if (ev.event === "tool_failed") {
            setLiveStatus(`Tool unavailable: ${String(ev.data.tool_name ?? "")}`);
          } else if (ev.event === "clarification_required") {
            setMessages((ms) =>
              ms.map((m) =>
                m.id === pendingId
                  ? { id: pendingId, role: "assistant", content: String(ev.data.question ?? "Please clarify."), status: "clarification_required", runId: ev.run_id }
                  : m
              )
            );
          } else if (ev.event === "run_failed") {
            setMessages((ms) =>
              ms.map((m) =>
                m.id === pendingId
                  ? { id: pendingId, role: "assistant", content: String(ev.data.reply ?? ev.data.message ?? "Run failed."), error: true, status: String(ev.data.status ?? "failed"), runId: ev.run_id }
                  : m
              )
            );
          }
        },
      });

      if (finalRes) {
        const mappedSteps: ToolStep[] = finalRes.tool_trace.map((t) => ({
          tool: t.tool_name,
          ok: t.ok,
          detail: t.arguments_preview ? JSON.stringify(t.arguments_preview) : t.summary,
          row_count: t.row_count,
          error: t.error,
          preview: t.preview ?? null,
        }));
        setMessages((ms) =>
          ms.map((m) =>
            m.id === pendingId
              ? {
                  id: pendingId,
                  role: "assistant",
                  content: finalRes!.reply,
                  steps: mappedSteps,
                  runId: finalRes!.run_id,
                  mode: finalRes!.execution_mode,
                  status: finalRes!.status,
                  citations: finalRes!.citations,
                  tables: finalRes!.tables,
                  warnings: finalRes!.warnings,
                  followUps: finalRes!.suggested_follow_ups,
                  verified: finalRes!.verification.passed,
                  animate: false,
                }
              : m
          )
        );
      }
    } catch (err) {
      if ((err as Error).name === "AbortError") {
        setMessages((ms) =>
          ms.map((m) => (m.id === pendingId ? { id: pendingId, role: "assistant", content: "Generation stopped.", status: "cancelled" } : m))
        );
      } else {
        const msg = err instanceof Error ? err.message : "Could not reach unified agent endpoint.";
        setMessages((ms) => ms.map((m) => (m.id === pendingId ? { id: pendingId, role: "assistant", content: msg, error: true } : m)));
      }
    } finally {
      abortRef.current = null;
      setActiveRunId(null);
      setSending(false);
      setLiveStatus("");
    }
  };

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send(input);
    }
  };

  const markAnimated = (id: string) =>
    setMessages((ms) => ms.map((m) => (m.id === id ? { ...m, animate: false } : m)));

  const handleFeedback = (msgId: string, runId: string, rating: "up" | "down") => {
    setMessages((ms) => ms.map((m) => (m.id === msgId ? { ...m, feedback: rating } : m)));
    void submitAgentFeedback(runId, rating).catch(() => {});
  };

  return (
    <AnimatePresence>
      {open && (
        <>
          {!docked && (
            <motion.div
              key="scrim"
              className="fixed inset-0 z-40 bg-void/70 backdrop-blur-sm lg:hidden"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={onClose}
            />
          )}

          <motion.aside
            key="drawer"
            role="complementary"
            aria-label="AI financial advisor"
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={drawerTransition}
            className="fixed inset-y-0 right-0 z-40 flex w-full flex-col border-l border-border bg-card shadow-modal sm:w-[440px]"
          >
            {/* Header */}
            <header className="flex h-16 items-center gap-2 border-b border-border px-4">
              <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-mint-soft text-forest dark:bg-emerald/15 dark:text-emerald">
                <Sparkles className="h-4 w-4" />
                <span className="absolute bottom-0 right-0 h-2.5 w-2.5 rounded-full border-2 border-card bg-emerald" />
              </div>
              <div className="min-w-0 flex-1">
                <h2 className="text-xs font-bold text-ink-1">FinMind Unified AI</h2>
                <p className="truncate text-[10.5px] text-ink-3">
                  {isGuest ? "Guest Demo Mode · Synthetic Data" : liveStatus || "Backend Agent · SSE · Verified Tools"}
                </p>
              </div>

              {!isGuest && (
                <button
                  onClick={() => void handleNewConversation()}
                  aria-label="New conversation"
                  title="New conversation"
                  className="rounded-full p-2 text-ink-3 hover:bg-surface hover:text-ink-1"
                >
                  <MessageSquarePlus className="h-3.5 w-3.5" />
                </button>
              )}
              {!isGuest && conversations.length > 0 && (
                <button
                  onClick={() => setShowConvs((s) => !s)}
                  aria-label="Toggle conversations"
                  className="rounded-full px-2 py-1 text-[10px] font-semibold text-ink-3 hover:bg-surface hover:text-ink-1"
                >
                  {conversations.length}
                </button>
              )}
              {messages.length > 0 && (
                <button
                  onClick={() => setMessages([])}
                  aria-label="Clear chat"
                  className="rounded-full p-2 text-ink-3 hover:bg-surface hover:text-ink-1"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
              <button
                onClick={onToggleDock}
                aria-label={docked ? "Undock" : "Dock beside content"}
                className="hidden rounded-full p-2 text-ink-3 hover:bg-surface hover:text-ink-1 lg:block"
              >
                {docked ? <PanelRightClose className="h-3.5 w-3.5" /> : <PanelRightOpen className="h-3.5 w-3.5" />}
              </button>
              <button
                onClick={onClose}
                aria-label="Close"
                className="rounded-full p-2 text-ink-3 hover:bg-surface hover:text-ink-1"
              >
                <X className="h-4 w-4" />
              </button>
            </header>

            {/* Collapsible Conversation List */}
            {showConvs && !isGuest && (
              <div className="max-h-40 overflow-y-auto border-b border-border bg-surface/60 px-3 py-2">
                <ul className="space-y-1">
                  {conversations.map((c) => (
                    <li key={c.id} className="flex items-center justify-between gap-2 rounded-lg px-2 py-1 text-[11px] hover:bg-card">
                      <button
                        type="button"
                        onClick={() => {
                          setActiveConvId(c.id);
                          setShowConvs(false);
                        }}
                        className={clsx("min-w-0 flex-1 truncate text-left", activeConvId === c.id ? "font-semibold text-emerald" : "text-ink-2")}
                      >
                        {c.title}
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDeleteConversation(c.id)}
                        aria-label={`Delete ${c.title}`}
                        className="text-ink-4 hover:text-danger"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Messages Thread */}
            <div
              ref={scroller}
              onScroll={(e) => {
                const el = e.currentTarget;
                stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
              }}
              className="flex-1 overflow-y-auto px-4 py-4"
            >
              <div ref={inner} className="space-y-4">
                {messages.length === 0 && (
                  <div className="pt-8 text-center">
                    <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-mint-soft text-forest dark:bg-emerald/15 dark:text-emerald">
                      <Sparkles className="h-5 w-5" />
                    </div>
                    <p className="text-sm font-bold text-ink-1">Unified Financial Intelligence</p>
                    <p className="mx-auto mt-1 max-w-[290px] text-xs leading-relaxed text-ink-3">
                      Evidence-grounded answers from SQL, encrypted documents, and reviewed tax rules. No fabricated figures or tool calls.
                    </p>
                  </div>
                )}

                {messages.map((m) =>
                  m.role === "user" ? (
                    <motion.div
                      key={m.id}
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      className="flex justify-end"
                    >
                      <p className="max-w-[82%] whitespace-pre-wrap break-words rounded-2xl rounded-br-sm bg-forest px-3.5 py-2.5 text-xs font-medium leading-relaxed text-white dark:bg-emerald dark:text-void">
                        {m.content}
                      </p>
                    </motion.div>
                  ) : m.pending ? (
                    <div key={m.id} className="flex items-end gap-2">
                      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-emerald/25 bg-mint-soft text-forest dark:bg-emerald/15 dark:text-emerald">
                        <Sparkles className="h-3.5 w-3.5" />
                      </span>
                      <Thinking />
                    </div>
                  ) : (
                    <div key={m.id} className="space-y-2">
                      <AssistantMessage msg={m} onAnimated={markAnimated} onInspectSql={onInspectSql} />

                      {/* Structured metadata badges, tables, citations, warnings, follow-ups, feedback */}
                      {m.mode && (
                        <div className="flex flex-wrap items-center gap-1.5 pl-9 text-[10px]">
                          <span className="rounded-full border border-border bg-surface px-2 py-0.5 text-ink-3">
                            {m.mode.replace(/_/g, " ")}
                          </span>
                          {m.verified !== undefined && (
                            <span
                              className={clsx(
                                "inline-flex items-center gap-1 rounded-full border px-2 py-0.5",
                                m.verified ? "border-emerald/30 bg-emerald/10 text-emerald" : "border-amber-500/30 bg-amber-500/10 text-amber-500"
                              )}
                            >
                              {m.verified ? <CheckCircle2 className="h-2.5 w-2.5" /> : <ShieldAlert className="h-2.5 w-2.5" />}
                              {m.verified ? "Verified" : "Review"}
                            </span>
                          )}
                          {m.runId && !isGuest && (
                            <span className="ml-auto flex items-center gap-1">
                              <button
                                type="button"
                                aria-label="Helpful"
                                onClick={() => handleFeedback(m.id, m.runId!, "up")}
                                className={clsx("rounded p-1 hover:bg-surface", m.feedback === "up" ? "text-emerald" : "text-ink-4")}
                              >
                                <ThumbsUp className="h-3 w-3" />
                              </button>
                              <button
                                type="button"
                                aria-label="Not helpful"
                                onClick={() => handleFeedback(m.id, m.runId!, "down")}
                                className={clsx("rounded p-1 hover:bg-surface", m.feedback === "down" ? "text-danger" : "text-ink-4")}
                              >
                                <ThumbsDown className="h-3 w-3" />
                              </button>
                            </span>
                          )}
                        </div>
                      )}

                      {m.tables && m.tables.length > 0 && (
                        <div className="space-y-2 pl-9">
                          {m.tables.map((t, ti) => (
                            <div key={ti} className="overflow-x-auto rounded-xl border border-border bg-surface/60 p-2">
                              <p className="mb-1 text-[10px] font-semibold text-ink-2">{t.title}</p>
                              <table className="w-full text-left text-[10.5px]">
                                <thead className="border-b border-border text-ink-4">
                                  <tr>
                                    {t.columns.map((c) => (
                                      <th key={c} className="py-1 pr-2">{c}</th>
                                    ))}
                                  </tr>
                                </thead>
                                <tbody className="num divide-y divide-border/50">
                                  {t.rows.map((r, ri) => (
                                    <tr key={ri}>
                                      {r.map((cell, ci) => (
                                        <td key={ci} className="py-1 pr-2 text-ink-2">{String(cell ?? "")}</td>
                                      ))}
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          ))}
                        </div>
                      )}

                      {m.citations && m.citations.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 pl-9">
                          {m.citations.map((c) => (
                            <span
                              key={c.citation_id}
                              className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2 py-0.5 text-[10px] text-ink-3"
                            >
                              <BookOpen className="h-2.5 w-2.5 text-emerald" />
                              {c.title}
                              {c.locator ? ` · ${c.locator}` : ""}
                            </span>
                          ))}
                        </div>
                      )}

                      {m.warnings && m.warnings.length > 0 && (
                        <div className="pl-9 text-[10.5px] text-amber-500">
                          {m.warnings.map((w, wi) => (
                            <p key={wi}>• {w}</p>
                          ))}
                        </div>
                      )}

                      {m.error && lastPrompt && (
                        <div className="pl-9">
                          <button
                            type="button"
                            onClick={() => void send(lastPrompt)}
                            className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-1 text-[10.5px] font-medium text-ink-2 hover:border-emerald/40"
                          >
                            <RotateCcw className="h-3 w-3" />
                            Retry
                          </button>
                        </div>
                      )}

                      {m.followUps && m.followUps.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 pl-9">
                          {m.followUps.map((f) => (
                            <button
                              key={f}
                              type="button"
                              onClick={() => void send(f)}
                              className="rounded-full border border-border bg-card px-2.5 py-1 text-[10px] text-ink-2 hover:border-emerald/40 hover:text-ink-1"
                            >
                              {f}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  )
                )}
              </div>
            </div>

            {/* Footer Floating Composer */}
            <footer className="border-t border-border p-3">
              {messages.length === 0 && (
                <div className="mb-2.5 flex flex-wrap gap-1.5">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      onClick={() => void send(s)}
                      className="rounded-full border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-ink-2 transition-colors hover:border-emerald/40 hover:text-ink-1"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              )}

              <div className="flex items-end gap-2 rounded-full border border-border bg-surface px-3 py-1.5 focus-within:border-border-strong">
                <textarea
                  ref={area}
                  value={input}
                  rows={1}
                  maxLength={2000}
                  onChange={(e) => {
                    setInput(e.target.value);
                    e.currentTarget.style.height = "auto";
                    e.currentTarget.style.height = `${Math.min(e.currentTarget.scrollHeight, 100)}px`;
                  }}
                  onKeyDown={onKey}
                  placeholder="Ask about spending, documents, or tax rules..."
                  aria-label="Message the AI advisor"
                  className="max-h-[100px] min-h-[28px] flex-1 resize-none bg-transparent px-1 py-1 text-xs text-ink-1 placeholder:text-ink-4 focus:outline-none focus-visible:ring-0 focus-visible:ring-offset-0"
                />
                {sending ? (
                  <button
                    type="button"
                    onClick={stopGeneration}
                    aria-label="Stop generation"
                    className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-danger/15 text-danger hover:bg-danger/25"
                  >
                    <Square className="h-3 w-3 fill-current" />
                  </button>
                ) : (
                  <button
                    onClick={() => void send(input)}
                    disabled={!input.trim()}
                    aria-label="Send message"
                    className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-mint text-forest transition-[background-color,opacity,transform] duration-[160ms] ease-[var(--ease-out)] hover:bg-mint-hover active:scale-[0.97] disabled:opacity-35"
                  >
                    <ArrowUp className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </footer>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
