import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Loader2, QrCode, ShieldAlert, ShieldCheck, X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { useDebounced } from "@/hooks/useDebounced";
import { ApiError } from "@/lib/api";
import { formatINR } from "@/lib/format";
import { spring } from "@/lib/motion";
import { useAddTransaction, usePreview } from "@/lib/queries";
import { BUDGET_CATEGORIES, type AddTransactionResult, type Category } from "@/types";
import { FraudGauge } from "./FraudGauge";
import { ShapBars } from "./ShapBars";
import { useToast } from "./ui/Toast";

interface PresetScenario {
  label: string;
  vpa: string;
  amount: string;
  category: Category;
  note: string;
  badge: string;
}

const SCENARIOS: PresetScenario[] = [
  { label: "Safe Coffee", vpa: "thirdwave@okicici", amount: "320", category: "Food", note: "Third Wave Espresso", badge: "LOW" },
  { label: "Electronics", vpa: "flipkart@okaxis", amount: "12499", category: "Shopping", note: "Flipkart Wireless ANC", badge: "MED" },
  { label: "Scam / Probe", vpa: "kyc-prize@ybl", amount: "28500", category: "Shopping", note: "Unknown KYC Urgent Transfer", badge: "FRAUD" },
];

/**
 * Simulated UPI Payment & Real-Time Fraud Shield Interceptor.
 * Uses the live /transaction/preview LightGBM + TreeSHAP scorer as you type.
 * If risk >= HIGH/CRITICAL, the checkout card turns crimson and blocks until aborted or explicitly overridden.
 */
export function UpiPayModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const toast = useToast();
  const add = useAddTransaction();
  const [vpa, setVpa] = useState("swiggy@okaxis");
  const [amountText, setAmountText] = useState("450");
  const [category, setCategory] = useState<Category>("Food");
  const [note, setNote] = useState("UPI Merchant Payment");
  const [overrideConfirm, setOverrideConfirm] = useState(false);
  const [result, setResult] = useState<AddTransactionResult | null>(null);
  const vpaRef = useRef<HTMLInputElement>(null);

  const amount = Number(amountText.replace(/,/g, ""));
  const validAmount = Number.isFinite(amount) && amount > 0;
  const debouncedAmount = useDebounced(validAmount ? amount : 0, 280);
  const description = `${note.trim() || "UPI Pay"} · ${vpa.trim() || "upi"}`;

  const preview = usePreview(
    { amount: debouncedAmount, category, transaction_type: "expense", description },
    open && !result
  );

  useEffect(() => {
    if (!open) return;
    setVpa("swiggy@okaxis");
    setAmountText("450");
    setCategory("Food");
    setNote("UPI Merchant Payment");
    setOverrideConfirm(false);
    setResult(null);
    add.reset();
    const t = setTimeout(() => vpaRef.current?.focus(), 120);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", esc);
    return () => {
      clearTimeout(t);
      window.removeEventListener("keydown", esc);
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    setOverrideConfirm(false);
  }, [vpa, amountText, category, note]);

  const p = preview.data;
  const isBlocked = Boolean(p && (p.is_flagged || p.risk_level === "CRITICAL" || p.risk_level === "HIGH"));
  const isWarn = Boolean(p && !isBlocked && p.risk_level === "MEDIUM");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!validAmount || !vpa.trim() || add.isPending) return;
    if (isBlocked && !overrideConfirm) {
      setOverrideConfirm(true);
      return;
    }
    add.mutate(
      {
        description,
        merchant: vpa.trim(),
        amount,
        category,
        transaction_type: "expense",
      },
      {
        onSuccess: (res) => {
          setResult(res);
          toast.push({
            tone: res.is_flagged ? "error" : "success",
            title: res.is_flagged ? "UPI Payment Recorded (Flagged)" : "UPI Payment Cleared",
            body: `${formatINR(amount)} to ${vpa.trim()} · ${res.risk_level} (${res.fraud_score.toFixed(1)}%)`,
          });
        },
      }
    );
  };

  const errMsg = add.error instanceof ApiError ? add.error.detail : add.error ? "Payment failed." : null;

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-end justify-center md:items-center md:p-6">
          <motion.div
            className="absolute inset-0 bg-void/75 backdrop-blur-sm"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />

          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label="UPI Fraud Shield Simulator"
            initial={{ opacity: 0, y: 40, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 30, scale: 0.98 }}
            transition={spring}
            className={clsx(
              "glass-elevated relative max-h-[92vh] w-full overflow-y-auto rounded-b-none border-2 transition-colors duration-200 md:max-w-3xl md:rounded-b-2xl",
              isBlocked && !result
                ? "!border-danger/70 shadow-[0_0_40px_-12px_rgba(239,68,68,0.45)]"
                : isWarn && !result
                ? "!border-warn/60"
                : "border-border-strong"
            )}
          >
            {/* Header */}
            <div
              className={clsx(
                "flex items-center justify-between border-b px-5 py-4 transition-colors",
                isBlocked && !result ? "border-danger/30 bg-danger/10" : "border-border"
              )}
            >
              <div className="flex items-center gap-2.5">
                <span
                  className={clsx(
                    "flex h-9 w-9 items-center justify-center rounded-xl",
                    isBlocked && !result ? "bg-danger/20 text-danger" : "bg-mint-soft text-forest dark:bg-emerald/20 dark:text-emerald"
                  )}
                >
                  {isBlocked && !result ? <ShieldAlert className="h-5 w-5" /> : <QrCode className="h-5 w-5" />}
                </span>
                <div>
                  <h2 className="text-sm font-bold text-ink-1">UPI Pay · Fraud Shield Simulator</h2>
                  <p className="text-[11px] text-ink-3">
                    Real-time LightGBM + TreeSHAP interception before funds leave your account
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close"
                className="rounded-full p-2 text-ink-3 hover:bg-surface hover:text-ink-1"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {result ? (
              <div className="p-6 text-center space-y-4">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald/15 text-emerald">
                  <CheckCircle2 className="h-6 w-6" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-ink-1">Simulated UPI Payment Logged</h3>
                  <p className="num mt-1 text-xs text-ink-3">
                    {formatINR(amount)} → {vpa} · Risk {result.risk_level} ({result.fraud_score.toFixed(1)}%)
                  </p>
                </div>
                <div className="flex justify-center">
                  <FraudGauge value={result.fraud_score} level={result.risk_level} size={190} />
                </div>
                <div className="flex justify-center gap-3 pt-2">
                  <button
                    type="button"
                    onClick={() => {
                      setResult(null);
                      setOverrideConfirm(false);
                    }}
                    className="btn-secondary"
                  >
                    Try Another Payment
                  </button>
                  <button type="button" onClick={onClose} className="btn-primary">
                    Done
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={submit} className="grid gap-6 p-5 sm:p-6 md:grid-cols-[1fr_290px]">
                <div className="space-y-4">
                  {/* 1-Click Test Scenarios */}
                  <div>
                    <p className="label mb-2">Test Scenarios (1-Click)</p>
                    <div className="grid grid-cols-3 gap-2">
                      {SCENARIOS.map((s) => (
                        <button
                          key={s.label}
                          type="button"
                          onClick={() => {
                            setVpa(s.vpa);
                            setAmountText(s.amount);
                            setCategory(s.category);
                            setNote(s.note);
                            setOverrideConfirm(false);
                          }}
                          className={clsx(
                            "rounded-xl border px-2.5 py-2 text-left transition-colors",
                            s.badge === "FRAUD"
                              ? "border-danger/30 bg-danger/5 hover:bg-danger/10"
                              : "border-border bg-surface hover:border-border-strong"
                          )}
                        >
                          <span className="block text-[11px] font-semibold text-ink-1">{s.label}</span>
                          <span
                            className={clsx(
                              "num text-[10px] font-bold",
                              s.badge === "FRAUD" ? "text-danger" : s.badge === "MED" ? "text-warn" : "text-emerald"
                            )}
                          >
                            ₹{Number(s.amount).toLocaleString("en-IN")} · {s.badge}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* UPI ID */}
                  <div>
                    <label htmlFor="upi-vpa" className="label">Recipient UPI ID (VPA)</label>
                    <input
                      id="upi-vpa"
                      ref={vpaRef}
                      value={vpa}
                      onChange={(e) => setVpa(e.target.value)}
                      placeholder="merchant@okaxis"
                      className="field num mt-1.5"
                      required
                    />
                  </div>

                  {/* Amount & Category */}
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label htmlFor="upi-amt" className="label">Amount (₹)</label>
                      <input
                        id="upi-amt"
                        inputMode="decimal"
                        value={amountText}
                        onChange={(e) => setAmountText(e.target.value.replace(/[^\d.,]/g, ""))}
                        className="field num mt-1.5 text-lg font-bold"
                        required
                      />
                    </div>
                    <div>
                      <label htmlFor="upi-cat" className="label">Category</label>
                      <select
                        id="upi-cat"
                        value={category}
                        onChange={(e) => setCategory(e.target.value as Category)}
                        className="field mt-1.5"
                      >
                        {BUDGET_CATEGORIES.map((c) => (
                          <option key={c} value={c}>{c}</option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {/* Note */}
                  <div>
                    <label htmlFor="upi-note" className="label">Payment Note</label>
                    <input
                      id="upi-note"
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      placeholder="e.g. Dinner bill, Urgent KYC..."
                      className="field mt-1.5"
                    />
                  </div>

                  {/* Fraud Warning Banner when Blocked */}
                  {isBlocked && (
                    <div className="rounded-xl border border-danger/40 bg-danger/10 p-3.5 text-xs text-danger">
                      <div className="flex items-start gap-2">
                        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                        <div>
                          <p className="font-bold">Payment Blocked by FinMind Fraud Shield</p>
                          <p className="mt-0.5 text-[11px] opacity-90">
                            {overrideConfirm
                              ? "Click 'Override & Pay Anyway' below only if you are 100% certain you trust this recipient."
                              : "High fraud probability detected. Review the TreeSHAP factors on the right before proceeding."}
                          </p>
                        </div>
                      </div>
                    </div>
                  )}

                  {errMsg && <p className="rounded-lg bg-danger/10 px-3 py-2 text-xs text-danger">{errMsg}</p>}

                  <div className="flex items-center gap-2.5 pt-1">
                    {isBlocked && (
                      <button type="button" onClick={onClose} className="btn-secondary flex-1 py-2.5">
                        Abort Payment
                      </button>
                    )}
                    <button
                      type="submit"
                      disabled={!validAmount || !vpa.trim() || add.isPending}
                      className={clsx(
                        "flex-1 py-2.5 text-xs font-bold",
                        isBlocked ? "btn-danger !bg-danger !text-white" : "btn-primary"
                      )}
                    >
                      {add.isPending ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : isBlocked ? (
                        overrideConfirm ? "Override & Pay Anyway" : `Blocked (${p?.fraud_score.toFixed(0)}% Risk)`
                      ) : (
                        `Pay ${validAmount ? formatINR(amount) : ""}`
                      )}
                    </button>
                  </div>
                </div>

                {/* Right Live Shield Readout */}
                <aside
                  aria-live="polite"
                  className={clsx(
                    "flex flex-col justify-between rounded-2xl border p-4 transition-colors",
                    isBlocked
                      ? "border-danger/40 bg-danger/[0.06]"
                      : isWarn
                      ? "border-warn/40 bg-warn/[0.05]"
                      : "border-border bg-surface"
                  )}
                >
                  <div>
                    <p className="label flex items-center gap-1.5">
                      {isBlocked ? (
                        <ShieldAlert className="h-3.5 w-3.5 text-danger" />
                      ) : (
                        <ShieldCheck className="h-3.5 w-3.5 text-emerald" />
                      )}
                      <span>{isBlocked ? "Shield Intercepted" : "Live Fraud Shield"}</span>
                    </p>

                    {!validAmount ? (
                      <p className="mt-8 text-xs text-ink-3">Enter an amount to scan this UPI transfer.</p>
                    ) : !p ? (
                      <div className="mt-10 flex justify-center">
                        <Loader2 className="h-5 w-5 animate-spin text-ink-3" />
                      </div>
                    ) : (
                      <div className="mt-3 flex flex-col items-center gap-4">
                        <FraudGauge value={p.fraud_score} level={p.risk_level} size={185} />
                        <div className="w-full">
                          <ShapBars factors={p.risk_factors} compact />
                        </div>
                      </div>
                    )}
                  </div>

                  <p className="mt-4 text-[10px] leading-relaxed text-ink-4">
                    Simulation mode · Scores via LightGBM + TreeSHAP before committing to your ledger.
                  </p>
                </aside>
              </form>
            )}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
