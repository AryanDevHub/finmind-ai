import clsx from "clsx";
import { Check, Flag, HelpCircle, ShieldAlert } from "lucide-react";
import { useState } from "react";

import { useAuth } from "@/lib/auth";
import { submitRiskFeedback, type RiskFeedbackStatus } from "@/lib/riskApi";

interface Props {
  transactionId: string;
  modelVersion?: string | null;
  riskLevel?: string | null;
}

const OPTIONS: { status: RiskFeedbackStatus; label: string; icon: typeof Check }[] = [
  { status: "recognized", label: "Recognized", icon: Check },
  { status: "false_alert", label: "False Alert", icon: Flag },
  { status: "needs_review", label: "Needs Review", icon: HelpCircle },
  { status: "unrecognized", label: "Unrecognized", icon: ShieldAlert },
];

/**
 * Advisory user feedback control for risk alerts.
 * Feedback NEVER marks a transaction as confirmed fraud or auto-retrains the model.
 */
export function RiskFeedbackPanel({ transactionId, modelVersion, riskLevel }: Props) {
  const { state } = useAuth();
  const isGuest = state.status === "authed" && Boolean(state.isGuest);
  const [selected, setSelected] = useState<RiskFeedbackStatus | null>(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSelect(status: RiskFeedbackStatus) {
    setError(null);
    setMessage(null);
    if (isGuest) {
      setSelected(status);
      setMessage("Recorded locally for this guest demo session only.");
      return;
    }
    setSaving(true);
    try {
      const saved = await submitRiskFeedback(transactionId, status);
      setSelected(saved.feedback_status);
      setMessage(`Feedback saved (${saved.feedback_status.replace("_", " ")}). Does not auto-retrain or block payments.`);
    } catch {
      setError("Could not save feedback — backend database may be unavailable.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="rounded-lg border border-border bg-void p-3.5 space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <p className="label text-[10px]">Review Feedback (Advisory)</p>
        {modelVersion && (
          <span className="num text-[10px] text-ink-4" title="Active scoring model version">
            model {modelVersion}
          </span>
        )}
      </div>

      <div className="grid grid-cols-2 gap-1.5" role="group" aria-label="Risk alert review feedback">
        {OPTIONS.map(({ status, label, icon: Icon }) => {
          const active = selected === status;
          return (
            <button
              key={status}
              type="button"
              disabled={saving}
              onClick={() => handleSelect(status)}
              className={clsx(
                "flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald",
                active
                  ? "border-emerald bg-emerald/10 text-emerald"
                  : "border-border bg-card text-ink-2 hover:bg-surface"
              )}
            >
              <Icon className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">{label}</span>
            </button>
          );
        })}
      </div>

      <p className="text-[10.5px] leading-relaxed text-ink-4">
        {riskLevel === "HIGH" || riskLevel === "CRITICAL"
          ? "High model scores indicate unusual activity needing review — NOT confirmed fraud. Automated payment blocking is disabled."
          : "Scores reflect statistical patterns from synthetic training data. Your review does not auto-modify the model."}
      </p>

      {message && <p className="text-[11px] text-emerald">{message}</p>}
      {error && <p className="text-[11px] text-danger">{error}</p>}
    </div>
  );
}
