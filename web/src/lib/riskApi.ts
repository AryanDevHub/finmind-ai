import { api } from "./api";

export type RiskFeedbackStatus =
  | "recognized"
  | "unrecognized"
  | "false_alert"
  | "needs_review"
  | "unresolved";

export interface RiskFeedbackRecord {
  id: string;
  transaction_id: string;
  model_version: string;
  fraud_score: number;
  risk_level: string;
  feedback_status: RiskFeedbackStatus;
  note: string | null;
  updated_at: string;
}

export interface RiskPolicySummary {
  available: boolean;
  model_version: string;
  schema_version?: string;
  policy_version?: string;
  decision_support_only: boolean;
  auto_block_enabled: boolean;
  degraded?: boolean;
  disclaimer?: string;
}

export function submitRiskFeedback(
  transaction_id: string,
  feedback_status: RiskFeedbackStatus,
  note?: string
) {
  return api<RiskFeedbackRecord>("/api/risk/feedback", {
    method: "POST",
    json: { transaction_id, feedback_status, note: note || null },
  });
}

export function listRiskFeedback() {
  return api<RiskFeedbackRecord[]>("/api/risk/feedback");
}

export function fetchRiskPolicy() {
  return api<RiskPolicySummary>("/api/risk/policy");
}
