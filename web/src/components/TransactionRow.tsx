import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown, ChevronRight, ShieldAlert, Sparkles, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

import { CATEGORY_META } from "@/lib/categories";
import { formatINR, formatWhen } from "@/lib/format";
import { spring, staggerRowItem } from "@/lib/motion";
import type { Transaction } from "@/types";
import { FraudGauge } from "./FraudGauge";
import { ShapBars } from "./ShapBars";
import { RiskBadge } from "./ui/RiskBadge";

interface Props {
  tx: Transaction;
  onDelete: (id: string) => void;
  onInspect?: (tx: Transaction) => void;
  defaultOpen?: boolean;
}

/**
 * Precision Ledger Row
 * Crisp 1px hairline border, #121215 hover surface, 25ms stagger entrance.
 * Opens the 420px right-hand InspectionDrawer when `onInspect` is provided,
 * or expands inline when rendered standalone.
 */
export function TransactionRow({ tx, onDelete, onInspect, defaultOpen = false }: Props) {
  const [open, setOpen] = useState(defaultOpen);
  const [confirming, setConfirming] = useState(false);
  const { icon: Icon, color } = CATEGORY_META[tx.category];
  const expense = tx.transaction_type === "expense";
  const bank = tx.source === "bank_sync";

  useEffect(() => {
    if (!confirming) return;
    const id = setTimeout(() => setConfirming(false), 3500);
    return () => clearTimeout(id);
  }, [confirming]);

  const handleRowClick = () => {
    if (onInspect) {
      onInspect(tx);
    } else if (expense) {
      setOpen((o) => !o);
    }
  };

  const header = (
    <>
      {/* Category Icon */}
      <span
        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-border bg-void"
        style={{ color }}
      >
        <Icon className="h-3.5 w-3.5" />
      </span>

      {/* Description & Metadata */}
      <span className="min-w-0 flex-1">
        <span className="block truncate text-xs font-semibold text-ink-1">{tx.description}</span>
        <span className="mt-0.5 block truncate text-[11px] text-ink-3">
          {tx.category}
          {tx.merchant ? ` · ${tx.merchant}` : ""} · <span className="num">{formatWhen(tx.occurred_at)}</span>
          {bank ? " · Bank" : ""}
        </span>
      </span>

      {/* Financial Figure & Risk Pill */}
      <span className="flex shrink-0 flex-col items-end gap-1">
        <span className={clsx("num text-xs font-semibold", expense ? "text-ink-1" : "text-emerald")}>
          {expense ? "−" : "+"}
          {formatINR(tx.amount).replace("−", "")}
        </span>
        {expense && <RiskBadge level={tx.risk_level} estimate={!bank} />}
      </span>

      {onInspect ? (
        <ChevronRight className="ml-1 h-3.5 w-3.5 shrink-0 text-ink-4 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-ink-2" />
      ) : (
        expense && (
          <ChevronDown
            className={clsx(
              "ml-1 h-3.5 w-3.5 shrink-0 text-ink-3 transition-transform duration-200",
              open && "rotate-180"
            )}
          />
        )
      )}
    </>
  );

  return (
    <motion.li
      variants={staggerRowItem}
      className="group overflow-hidden border-b border-border last:border-b-0"
    >
      <div
        className={clsx(
          "transition-colors duration-150",
          tx.is_flagged && bank && "bg-danger/[0.03]"
        )}
      >
        {onInspect || expense ? (
          <button
            type="button"
            aria-expanded={!onInspect && expense ? open : undefined}
            onClick={handleRowClick}
            className="flex w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-surface"
          >
            {header}
          </button>
        ) : (
          <div className="flex w-full items-center gap-3 px-4 py-3">{header}</div>
        )}

        {!onInspect && (
          <AnimatePresence initial={false}>
            {open && expense && (
              <motion.div
                key="drawer"
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: "auto", opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={spring}
                className="overflow-hidden"
              >
                <div className="border-t border-border bg-void/60 p-4 sm:p-5">
                  <div className="mb-3.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-emerald">
                    <Sparkles className="h-3 w-3" />
                    <span>{bank ? "ML Fraud Diagnostics" : "Risk estimate"}</span>
                  </div>

                  {!bank && (
                    <p className="mb-3 text-[11px] leading-relaxed text-ink-3">
                      You entered this transaction manually, so this score is an illustrative estimate, not a fraud verdict.
                      Fraud alerts apply to bank-synced transactions.
                    </p>
                  )}

                  <div className="grid items-center gap-6 md:grid-cols-[200px_1fr]">
                    <div className="flex justify-center">
                      <FraudGauge value={tx.fraud_score} level={tx.risk_level} size={190} />
                    </div>
                    <div>
                      <p className="label mb-2">SHAP Feature Attributions</p>
                      <ShapBars factors={tx.fraud_factors ?? []} />
                    </div>
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-3">
                    <div className="flex items-center gap-2 text-xs text-ink-3">
                      {tx.is_anomaly && (
                        <span className="inline-flex items-center gap-1 rounded border border-warn/20 bg-warn/10 px-2 py-0.5 text-[10px] font-semibold text-warn">
                          <ShieldAlert className="h-3 w-3" /> Unusual spending pattern
                        </span>
                      )}
                      <span className="num font-semibold">{formatINR(tx.amount, { decimals: true })}</span>
                    </div>

                    <motion.button
                      type="button"
                      whileTap={{ scale: 0.97 }}
                      transition={spring}
                      onClick={() => (confirming ? onDelete(tx.id) : setConfirming(true))}
                      className={clsx(
                        "btn-danger relative overflow-hidden py-1 px-3 text-xs",
                        confirming && "!bg-danger !text-white"
                      )}
                    >
                      <Trash2 className="h-3 w-3" />
                      <span>{confirming ? "Confirm Delete" : "Delete"}</span>
                      {confirming && (
                        <motion.span
                          className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-white/70"
                          initial={{ scaleX: 1 }}
                          animate={{ scaleX: 0 }}
                          transition={{ duration: 3.5, ease: "linear" }}
                        />
                      )}
                    </motion.button>
                  </div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        )}
      </div>
    </motion.li>
  );
}
