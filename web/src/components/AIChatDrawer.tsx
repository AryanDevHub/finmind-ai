import clsx from "clsx";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ArrowUp, PanelRightClose, PanelRightOpen, Sparkles, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { useTypewriter } from "@/hooks/useTypewriter";
import { api, ApiError } from "@/lib/api";
import { answerCaAdvisor, isCaOrTaxQuery } from "@/lib/caAdvisor";
import { drawerTransition } from "@/lib/motion";
import type { ChatMessage, ChatResponse, ToolStep, Transaction } from "@/types";
import { ToolCallCard } from "./ToolCallCard";

const SUGGESTIONS = [
  "Compare Old vs New tax regime",
  "Audit my Form 16 & AIS",
  "How can I save more tax under 80C?",
  "Analyze my cash flow",
  "How much did I spend on Food last month?",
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

interface Props {
  open: boolean;
  docked: boolean;
  onClose: () => void;
  onToggleDock: () => void;
  onInspectSql?: (step: ToolStep) => void;
  transactions?: Transaction[];
}

/** Instagram-DM-inspired sleek AI Financial Advisor Drawer with SQL Guard traces. */
export function AIChatDrawer({ open, docked, onClose, onToggleDock, onInspectSql, transactions: txs = [] }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const stick = useRef(true);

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

  const send = async (text: string) => {
    const q = text.trim();
    if (!q || sending) return;
    const history = messages
      .filter((m) => !m.pending && !m.error)
      .slice(-20)
      .map((m) => ({ role: m.role, content: m.content }));
    const pendingId = uid();
    stick.current = true;
    setMessages((ms) => [
      ...ms,
      { id: uid(), role: "user", content: q },
      { id: pendingId, role: "assistant", content: "", pending: true },
    ]);
    setInput("");
    setSending(true);

    try {
      const res = isCaOrTaxQuery(q)
        ? answerCaAdvisor(q, txs)
        : await api<ChatResponse>("/chat", {
            method: "POST",
            json: { message: q, chat_history: history },
            timeoutMs: 60_000,
          });
      setMessages((ms) =>
        ms.map((m) =>
          m.id === pendingId
            ? { id: pendingId, role: "assistant", content: res.reply, steps: res.tool_trace, animate: true }
            : m
        )
      );
    } catch (e) {
      const msg =
        e instanceof ApiError
          ? e.status === 503
            ? "The AI advisor is not configured (GROQ_API_KEY missing)."
            : e.status === 429
            ? "Rate limit exceeded. Please wait a moment."
            : e.detail
          : "Unexpected error communicating with AI advisor.";
      setMessages((ms) =>
        ms.map((m) => (m.id === pendingId ? { id: pendingId, role: "assistant", content: msg, error: true } : m))
      );
    } finally {
      setSending(false);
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
            className="fixed inset-y-0 right-0 z-40 flex w-full flex-col border-l border-border bg-card shadow-modal sm:w-[420px]"
          >
            {/* Header */}
            <header className="flex h-16 items-center gap-3 border-b border-border px-4">
              <div className="relative flex h-9 w-9 items-center justify-center rounded-full bg-mint-soft text-forest dark:bg-emerald/15 dark:text-emerald">
                <Sparkles className="h-4 w-4" />
                <span className="absolute bottom-0 right-0 h-2.5 w-2.5 rounded-full border-2 border-card bg-emerald" />
              </div>
              <div className="min-w-0 flex-1">
                <h2 className="text-xs font-bold text-ink-1">FinMind AI Advisor</h2>
                <p className="truncate text-[10.5px] text-ink-3">Active now · Read-only SQL Guard + RAG</p>
              </div>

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
                  <div className="pt-10 text-center">
                    <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-mint-soft text-forest dark:bg-emerald/15 dark:text-emerald">
                      <Sparkles className="h-5 w-5" />
                    </div>
                    <p className="text-sm font-bold text-ink-1">What can I help with?</p>
                    <p className="mx-auto mt-1 max-w-[270px] text-xs leading-relaxed text-ink-3">
                      Ask about your cashflow, recurring bills, budgets, or flagged alerts. Every SQL query is auditable.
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
                    <AssistantMessage key={m.id} msg={m} onAnimated={markAnimated} onInspectSql={onInspectSql} />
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
                  placeholder="Message FinMind AI..."
                  aria-label="Message the AI advisor"
                  className="max-h-[100px] min-h-[28px] flex-1 resize-none bg-transparent px-1 py-1 text-xs text-ink-1 placeholder:text-ink-4 focus:outline-none focus-visible:ring-0 focus-visible:ring-offset-0"
                />
                <button
                  onClick={() => void send(input)}
                  disabled={sending || !input.trim()}
                  aria-label="Send message"
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-mint text-forest transition-[background-color,opacity,transform] duration-[160ms] ease-[var(--ease-out)] hover:bg-mint-hover active:scale-[0.97] disabled:opacity-35"
                >
                  <ArrowUp className="h-3.5 w-3.5" />
                </button>
              </div>
            </footer>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
