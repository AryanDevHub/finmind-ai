import clsx from "clsx";
import { ArrowUp, Database, Loader2, Maximize2, Sparkles } from "lucide-react";
import { useState, type FormEvent } from "react";

import { api, ApiError } from "@/lib/api";
import type { ChatResponse, ToolStep } from "@/types";

const QUICK_PROMPTS = [
  "Analyze my cash flow",
  "Any fraud risks this week?",
  "Find my recurring charges",
  "Top spending category?",
];

interface Props {
  onOpenDrawer: () => void;
  onInspectSql?: (step: ToolStep) => void;
}

/** Inline "What Can I help with?" AI Assistant card (Fynix top-right pattern) wired to /chat + SQL Guard. */
export function InlineAIAssistant({ onOpenDrawer, onInspectSql }: Props) {
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState<string | null>(null);
  const [trace, setTrace] = useState<ToolStep[]>([]);
  const [error, setError] = useState<string | null>(null);

  const ask = async (q: string) => {
    const prompt = q.trim();
    if (!prompt || busy) return;
    setBusy(true);
    setError(null);
    setInput("");
    try {
      const res = await api<ChatResponse>("/chat", {
        method: "POST",
        json: { message: prompt, chat_history: [] },
        timeoutMs: 60_000,
      });
      setReply(res.reply);
      setTrace(res.tool_trace ?? []);
    } catch (e) {
      setError(
        e instanceof ApiError
          ? e.status === 503
            ? "AI Advisor requires GROQ_API_KEY on the backend."
            : e.detail
          : "Could not reach AI Advisor."
      );
    } finally {
      setBusy(false);
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void ask(input);
  };

  return (
    <div className="glass-static flex h-full flex-col justify-between p-5">
      {/* Header */}
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-ink-2">AI Assistant</span>
        <button
          type="button"
          onClick={onOpenDrawer}
          title="Open full AI Advisor drawer"
          className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-1 text-[10px] font-medium text-ink-3 transition-colors hover:border-border-strong hover:text-ink-1"
        >
          <Maximize2 className="h-3 w-3" />
          <span>Full Chat</span>
        </button>
      </div>

      {/* Center Prompt / Response Area */}
      <div className="my-4 flex-1">
        {!reply && !error && !busy ? (
          <div className="flex flex-col items-center py-2 text-center">
            <div className="mb-2.5 flex h-11 w-11 items-center justify-center rounded-full bg-mint-soft text-forest dark:bg-emerald/15 dark:text-emerald">
              <Sparkles className="h-5 w-5" />
            </div>
            <h3 className="text-sm font-bold tracking-tight text-ink-1">What Can I help with?</h3>
            <div className="mt-3 flex flex-wrap justify-center gap-1.5">
              {QUICK_PROMPTS.map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => void ask(p)}
                  className="rounded-full border border-border bg-surface px-2.5 py-1 text-[10.5px] font-medium text-ink-2 transition-colors hover:border-emerald/40 hover:text-ink-1"
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
        ) : busy ? (
          <div className="flex items-center justify-center gap-2 py-8 text-xs text-ink-3">
            <Loader2 className="h-4 w-4 animate-spin text-emerald" />
            <span>Running sandboxed SQL Guard query…</span>
          </div>
        ) : error ? (
          <div className="rounded-xl border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
            {error}
          </div>
        ) : (
          <div className="space-y-2.5">
            <p className="rounded-xl border border-border bg-surface p-3 text-xs leading-relaxed text-ink-1">
              {reply?.replace(/\*\*/g, "")}
            </p>
            {trace.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                {trace.map((step, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => onInspectSql?.(step)}
                    className="inline-flex items-center gap-1.5 rounded-full border border-emerald/30 bg-mint-soft px-2.5 py-1 text-[10.5px] font-semibold text-forest transition-colors hover:bg-mint dark:bg-emerald/15 dark:text-emerald"
                  >
                    <Database className="h-3 w-3" />
                    <span>Inspect SQL ({step.row_count} rows)</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Input Bar */}
      <form onSubmit={onSubmit} className="rounded-2xl border border-border bg-surface p-2 focus-within:border-border-strong">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask anything about your finances..."
          aria-label="Ask AI Assistant"
          className="w-full bg-transparent px-2 py-1 text-xs text-ink-1 placeholder:text-ink-4 focus:outline-none"
        />
        <div className="mt-2 flex items-center justify-between gap-2 px-1">
          <div className="flex items-center gap-1.5 text-[10px] font-medium text-ink-3">
            <span className="rounded-full border border-border bg-card px-2 py-0.5">SQL Guard</span>
            <span className="rounded-full border border-border bg-card px-2 py-0.5">pgvector RAG</span>
          </div>
          <button
            type="submit"
            disabled={busy || !input.trim()}
            className={clsx(
              "inline-flex items-center gap-1 rounded-full px-3 py-1 text-[11px] font-semibold transition-all",
              "bg-mint text-forest hover:bg-mint-hover disabled:opacity-40"
            )}
          >
            <ArrowUp className="h-3 w-3" />
            <span>Send</span>
          </button>
        </div>
      </form>
    </div>
  );
}
