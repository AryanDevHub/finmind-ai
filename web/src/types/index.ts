/**
 * Domain types. They mirror the FastAPI response schemas (backend/schemas.py) 1:1, so a rename on the
 * server shows up here as a compile error instead of a runtime surprise.
 */

export const CATEGORIES = [
  "Food", "Transport", "Shopping", "Entertainment", "Bills", "Health", "Education", "Salary", "Investment", "Other",
] as const;
export type Category = (typeof CATEGORIES)[number];
/** Categories a budget can be set for (income categories excluded). */
export const BUDGET_CATEGORIES = CATEGORIES.filter((c) => c !== "Salary" && c !== "Investment") as readonly Category[];

export type TransactionType = "income" | "expense";
export type RiskLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
/** Session-level threat indicator derived from recent flagged activity (see lib/risk.ts). */
export type ThreatLevel = "clear" | "moderate" | "high";
/** Where a transaction came from. Only bank-synced rows get a real fraud verdict; manual rows get a risk estimate. */
export type TransactionSource = "manual" | "bank_sync";

export interface User {
  id: string;
  username: string;
  email: string;
  role?: "user" | "admin";
}

/**
 * One TreeSHAP attribution for a scored transaction. `contribution` is in LOG-ODDS of the raw model:
 * positive pushes toward fraud, negative away. The API returns only the top 3 drivers.
 */
export interface SHAPValue {
  feature: string;
  label: string;
  value: number;
  contribution: number;
  direction: "increases_risk" | "decreases_risk";
}

export interface Transaction {
  id: string;
  description: string;
  merchant: string | null;
  amount: number;
  category: Category;
  transaction_type: TransactionType;
  occurred_at: string; // ISO-8601, UTC
  fraud_score: number; // 0..100, calibrated probability
  risk_level: RiskLevel;
  is_flagged: boolean;
  fraud_factors: SHAPValue[] | null;
  is_anomaly: boolean;
  source: TransactionSource;
  model_version?: string | null;
}

export interface NewTransaction {
  description: string;
  merchant?: string;
  amount: number;
  category: Category;
  transaction_type: TransactionType;
}

export interface AddTransactionResult {
  id: string;
  fraud_score: number;
  risk_level: RiskLevel;
  is_flagged: boolean;
  risk_factors: SHAPValue[];
  model_version: string | null;
  /** true when Redis velocity features were unavailable and neutral defaults were used. */
  degraded: boolean;
}

/** What the model would say right now. Nothing is stored. */
export interface RiskPreview {
  fraud_score: number;
  risk_level: RiskLevel;
  is_flagged: boolean;
  risk_factors: SHAPValue[];
  degraded: boolean;
}

export interface Budget {
  category: Category;
  month: string; // YYYY-MM
  limit_amount: number;
  spent_amount: number;
  percent_used: number;
  over_budget: boolean;
}

/** Aggregates behind the "ML Fraud Alerts" card and the global threat pulse. */
export interface FraudMetrics {
  flaggedCount: number;
  criticalCount: number;
  amountAtRisk: number;
  avgScore: number;
  recentFlagged: number;
  recentCritical: number;
  threat: ThreatLevel;
}

export interface Anomaly {
  id: string;
  description: string;
  amount: number;
  category: Category;
  occurred_at: string;
  anomaly_score: number;
  method: string;
  reason: string;
}

export interface AnomalyReport {
  status: "ok" | "pending" | "insufficient_data";
  method: "isolation_forest" | "mad" | null;
  scored_at: string | null;
  expense_count: number;
  min_required: number;
  anomalies: Anomaly[];
  message: string | null;
}

export interface ForecastWeek {
  week_start: string;
  mean: number;
  lo80: number;
  hi80: number;
  lo95: number;
  hi95: number;
}

export type ForecastResponse =
  | { status: "pending" }
  | { status: "insufficient_data"; history_weeks: number; min_required_weeks: number }
  | {
      status: "ok";
      model: string;
      interval_method: "conformal" | "parametric";
      history_weeks: number;
      weekly: ForecastWeek[];
      total_next_4_weeks: number;
      computed_at?: string;
    };

/** One tool invocation the AI advisor made, with the first rows of its result. */
export interface ToolStep {
  tool: "run_sql_query" | "semantic_search_transactions" | (string & {});
  ok: boolean;
  /** The SQL that ran, or the semantic query. */
  detail: string;
  row_count: number;
  error: string | null;
  preview: { columns: string[]; rows: unknown[][] } | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  steps?: ToolStep[];
  /** Waiting for the API. */
  pending?: boolean;
  error?: boolean;
  /** Play the tool-step + typewriter reveal (only for messages that just arrived). */
  animate?: boolean;
}

export interface ChatResponse {
  reply: string;
  tool_trace: ToolStep[];
}

// ───────────────────────────── Data Engineering ─────────────────────────
export interface PipelineRun {
  pipeline_run_id: string;
  batch_id: string;
  pipeline_name: string;
  execution_status: "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED" | string;
  start_time: string;
  end_time: string | null;
  records_extracted: number;
  records_processed: number;
  records_rejected: number;
  records_written: number;
  execution_duration: number;
  error_message: string | null;
  execution_environment: string;
  source_watermark: string | null;
  target_watermark: string | null;
  quality_score: number | null;
}

export interface DEOverview {
  has_runs: boolean;
  last_successful_run: PipelineRun | null;
  latest_run: PipelineRun | null;
  total_runs: number;
  failed_batches: number;
  total_records_processed: number;
  total_valid_records: number;
  total_rejected_records: number;
  latest_quality_score: number | null;
}

export interface DataQualityReport {
  batch_id: string;
  pipeline_status: string;
  generated_at: string;
  processing_duration_seconds: number;
  total_records: number;
  valid_records: number;
  rejected_records: number;
  duplicate_records: number;
  missing_value_counts: Record<string, number>;
  rule_failure_counts: Record<string, number>;
  quality_score: number;
  quality_score_formula: string;
}

export interface DailyTransactionMetric {
  full_date: string;
  transaction_count: number;
  total_expense: number;
  total_income: number;
  total_refunds: number;
  flagged_count: number;
  avg_fraud_score: number;
}

export interface MonthlyTransactionMetric {
  year_month: string;
  transaction_count: number;
  active_users: number;
  total_expense: number;
  total_income: number;
  flagged_count: number;
  avg_fraud_score: number;
}

export interface CategorySpendingMetric {
  category_name: string;
  transaction_count: number;
  net_amount: number;
  avg_amount: number;
  flagged_count: number;
  share_pct: number;
}

export interface FraudTrendMetric {
  full_date: string;
  risk_level: string;
  transaction_count: number;
  flagged_count: number;
  flagged_amount: number;
  avg_fraud_score: number;
}

export interface WarehouseSummary {
  backend: string;
  total_fact_rows: number;
  dim_users: number;
  dim_dates: number;
  dim_categories: number;
  dim_merchants: number;
}

export interface DEHealth {
  status: "healthy" | "degraded";
  postgres_dw_ready: boolean;
  redis_ready: boolean;
  azure_configured: boolean;
}

export interface PipelineTriggerResponse {
  status: "queued";
  pipeline_run_id: string;
  batch_id: string;
  message: string;
}