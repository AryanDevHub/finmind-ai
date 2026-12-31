import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Database, Search, ShieldAlert, Sparkles, Trash2, X, XCircle } from "lucide-react";
import { useEffect, useState } from "react";

import { CATEGORY_META } from "@/lib/categories";
import { formatINR, formatWhen } from "@/lib/format";
import { drawerTransition } from "@/lib/motion";
import type { ToolStep, Transaction } from "@/types";
import { FraudGauge } from "./FraudGauge";
import { RiskFeedbackPanel } from "./RiskFeedbackPanel";
import { ShapBars } from "./ShapBars";
import { highlightSql, previewJson } from "./ToolCallCard";
import { RiskBadge } from "./ui/RiskBadge";

export type InspectionTarget =
  | { kind: "transaction"; tx: Transaction }
  | { kind: "sql"; step: ToolStep };

interface Props {
  target: InspectionTarget | null;
  onClose: () => void;
  onDeleteTransaction?: (id: string) => void;
}

/** 420px right-hand slide-over inspection drawer for Transactions (ML + TreeSHAP) and SQL Guard queries. */
export function InspectionDrawer({ target, onClose, onDeleteTransaction }: Props) {
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    setConfirming(false);
  }, [target]);

  useEffect(() => {
    if (!confirming) return;
    const id = setTimeout(() => setConfirming(false), 3500);
    return () => clearTimeout(id);
  }, [confirming]);

  useEffect(() => {
    if (!target) return;
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [target, onClose]);

  return (
    <AnimatePresence>
      {target && (
        <>
          <motion.div
            key="inspect-scrim"
            className="fixed inset-0 z-40 bg-void/70 backdrop-blur-sm"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />
          <motion.aside
            key="inspect-drawer"
            role="dialog"
            aria-modal="true"
            aria-label={target.kind === "transaction" ? "Transaction inspection" : "SQL Guard inspection"}
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={drawerTransition}
            className="fixed inset-y-0 right-0 z-50 flex w-full flex-col border-l border-border bg-card shadow-modal sm:w-[420px]"
          >
            {/* Header */}
            <header className="flex h-14 shrink-0 items-center justify-between border-b border-border px-5">
              <div className="flex items-center gap-2">
                {target.kind === "transaction" ? (
                  <Sparkles className="h-4 w-4 text-emerald" />
                ) : (
                  <Database className="h-4 w-4 text-emerald" />
                )}
                <h2 className="text-xs font-semibold uppercase tracking-[0.08em] text-ink-1">
                  {target.kind === "transaction"
                    ? target.tx.source === "bank_sync"
                      ? "ML Fraud Diagnostics"
                      : "Transaction Risk Estimate"
                    : "SQL Guard Trace"}
                </h2>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close inspection drawer"
                className="rounded-md p-1.5 text-ink-3 transition-colors hover:bg-surface hover:text-ink-1"
              >
                <X className="h-4 w-4" />
              </button>
            </header>

            {/* Body */}
            <div className="flex-1 overflow-y-auto p-5">
              {target.kind === "transaction" ? (
                <TransactionInspectionBody
                  tx={target.tx}
                  confirming={confirming}
                  onRequestConfirm={() => setConfirming(true)}
                  onDelete={(id) => {
                    onDeleteTransaction?.(id);
                    onClose();
                  }}
                />
              ) : (
                <SqlInspectionBody step={target.step} />
              )}
            </div>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}

function TransactionInspectionBody({
  tx,
  confirming,
  onRequestConfirm,
  onDelete,
}: {
  tx: Transaction;
  confirming: boolean;
  onRequestConfirm: () => void;
  onDelete: (id: string) => void;
}) {
  const { icon: Icon, color } = CATEGORY_META[tx.category];
  const expense = tx.transaction_type === "expense";
  const bank = tx.source === "bank_sync";

  return (
    <div className="space-y-6">
      {/* Summary Header */}
      <div className="rounded-lg border border-border bg-void p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <span
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-border bg-card"
              style={{ color }}
            >
              <Icon className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-ink-1">{tx.description}</p>
              <p className="num mt-0.5 text-[11px] text-ink-3">
                {tx.category}
                {tx.merchant ? ` · ${tx.merchant}` : ""}
              </p>
            </div>
          </div>
          <div className="text-right shrink-0">
            <p className={clsx("num text-base font-bold", expense ? "text-ink-1" : "text-emerald")}>
              {expense ? "−" : "+"}
              {formatINR(tx.amount, { decimals: true }).replace("−", "")}
            </p>
            {expense && <RiskBadge level={tx.risk_level} estimate={!bank} className="mt-1" />}
          </div>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-2 border-t border-border pt-3 text-[11px]">
          <div>
            <span className="label block text-[10px]">Timestamp</span>
            <span className="num text-ink-2">{formatWhen(tx.occurred_at)}</span>
          </div>
          <div>
            <span className="label block text-[10px]">Ingestion Source</span>
            <span className="num text-ink-2">{bank ? "RBI AA Bank Sync" : "Manual Entry"}</span>
          </div>
        </div>
      </div>

      {/* ML Scoring & SHAP */}
      {expense ? (
        <>
          {!bank && (
            <p className="rounded-md border border-border bg-surface px-3 py-2 text-[11px] leading-relaxed text-ink-3">
              Entered manually — this score is an illustrative risk estimate, not a live bank-sync fraud verdict.
            </p>
          )}

          <div className="flex flex-col items-center rounded-lg border border-border bg-void p-5">
            <FraudGauge value={tx.fraud_score} level={tx.risk_level} size={200} />
          </div>

          <div>
            <p className="label mb-3">TreeSHAP Feature Attributions</p>
            <div className="rounded-lg border border-border bg-void p-4">
              <ShapBars factors={tx.fraud_factors ?? []} />
            </div>
          </div>

          <RiskFeedbackPanel
            transactionId={tx.id}
            modelVersion={tx.model_version}
            riskLevel={tx.risk_level}
          />

          {tx.is_anomaly && (
            <div className="flex items-center gap-2 rounded-md border border-warn/30 bg-warn/10 px-3 py-2 text-xs text-warn">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              <span>Flagged as an unusual spending pattern by nightly anomaly detection.</span>
            </div>
          )}
        </>
      ) : (
        <p className="rounded-lg border border-border bg-void p-4 text-xs text-ink-3">
          Income transactions are recorded in your ledger and excluded from fraud risk scoring.
        </p>
      )}

      {/* Delete Action */}
      <div className="border-t border-border pt-4 flex items-center justify-between">
        <span className="num text-[10px] text-ink-4">ID: {tx.id.slice(0, 8)}</span>
        <button
          type="button"
          onClick={() => (confirming ? onDelete(tx.id) : onRequestConfirm())}
          className={clsx("btn-danger relative overflow-hidden py-1.5 px-3 text-xs", confirming && "!bg-danger !text-white")}
        >
          <Trash2 className="h-3.5 w-3.5" />
          <span>{confirming ? "Confirm Delete" : "Delete"}</span>
        </button>
      </div>
    </div>
  );
}

function SqlInspectionBody({ step }: { step: ToolStep }) {
  const isSql = step.tool === "run_sql_query";
  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between rounded-lg border border-border bg-void p-4">
        <div className="flex items-center gap-2.5">
          {isSql ? <Database className="h-4 w-4 text-emerald" /> : <Search className="h-4 w-4 text-emerald" />}
          <div>
            <p className="text-xs font-semibold text-ink-1">{isSql ? "Sandboxed SQL Query" : "Semantic Vector Search"}</p>
            <p className="num text-[11px] text-ink-3">
              {step.ok ? `${step.row_count} row${step.row_count === 1 ? "" : "s"} returned` : "Execution failed"}
            </p>
          </div>
        </div>
        {step.ok ? (
          <CheckCircle2 className="h-4 w-4 text-emerald" />
        ) : (
          <XCircle className="h-4 w-4 text-danger" />
        )}
      </div>

      <div>
        <p className="label mb-2">{isSql ? "Executed SQL (Read-Only RLS)" : "Semantic Query"}</p>
        <pre className="num max-h-60 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-border bg-void p-3.5 text-[11.5px] leading-relaxed text-ink-2">
          {isSql ? highlightSql(step.detail) : step.detail}
        </pre>
      </div>

      <div>
        <p className="label mb-2">{step.ok ? "Result Preview" : "Database Error"}</p>
        <pre
          className={clsx(
            "num max-h-80 overflow-auto rounded-lg border border-border bg-void p-3.5 text-[11.5px] leading-relaxed",
            step.ok ? "text-ink-2" : "text-danger"
          )}
        >
          {step.ok ? previewJson(step) : step.error}
        </pre>
      </div>
    </div>
  );
}
