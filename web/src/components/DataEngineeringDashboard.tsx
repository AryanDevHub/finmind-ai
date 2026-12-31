import clsx from "clsx";
import { motion } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Database,
  History,
  Layers,
  Loader2,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ApiError } from "@/lib/api";
import { formatCompactINR, formatINR, formatWhen } from "@/lib/format";
import { container, item } from "@/lib/motion";
import {
  useDECategorySpending,
  useDEDailyTransactions,
  useDEDataQuality,
  useDEFraudTrends,
  useDEHealth,
  useDEMonthlyTransactions,
  useDEOverview,
  useDEPipelineRuns,
  useDEWarehouseSummary,
  useRetryDEBatch,
  useTriggerDEBackfill,
  useTriggerDEPipeline,
} from "@/lib/queries";
import { AXIS, ChartTooltip, GRID } from "./charts/ChartTooltip";
import { GlassCard } from "./ui/GlassCard";
import { Skeleton } from "./ui/Skeleton";
import { useToast } from "./ui/Toast";

type ConfirmAction =
  | { kind: "run" }
  | { kind: "backfill" }
  | { kind: "retry"; batchId: string };

const STATUS_BADGE: Record<string, string> = {
  COMPLETED: "border-emerald/30 bg-emerald/10 text-emerald",
  RUNNING: "border-amber-400/30 bg-amber-400/10 text-amber-400",
  QUEUED: "border-border bg-surface text-ink-2",
  FAILED: "border-danger/30 bg-danger/10 text-danger",
};

function EmptyNote({ text }: { text: string }) {
  return (
    <p className="rounded-md border border-border bg-void px-4 py-6 text-center text-xs text-ink-3">
      {text}
    </p>
  );
}

export function DataEngineeringDashboard() {
  const toast = useToast();
  const overview = useDEOverview();
  const runs = useDEPipelineRuns(20);
  const quality = useDEDataQuality();
  const daily = useDEDailyTransactions();
  const monthly = useDEMonthlyTransactions();
  const categories = useDECategorySpending();
  const fraudTrends = useDEFraudTrends();
  const warehouse = useDEWarehouseSummary();
  const health = useDEHealth();

  const triggerRun = useTriggerDEPipeline();
  const triggerBackfill = useTriggerDEBackfill();
  const retryBatch = useRetryDEBatch();

  const [confirm, setConfirm] = useState<ConfirmAction | null>(null);
  const [runRecords, setRunRecords] = useState(10_000);
  const [runSource, setRunSource] = useState<"synthetic" | "postgres">("synthetic");
  const [backfillStart, setBackfillStart] = useState("2026-11-01");
  const [backfillEnd, setBackfillEnd] = useState("2026-11-30");

  // Aggregate daily fraud counts across risk levels for chart clarity
  const dailyFraudSeries = useMemo(() => {
    const map = new Map<string, { date: string; flagged: number; avgScoreSum: number; count: number }>();
    for (const row of fraudTrends.data ?? []) {
      const cur = map.get(row.full_date) ?? { date: row.full_date, flagged: 0, avgScoreSum: 0, count: 0 };
      cur.flagged += row.flagged_count;
      cur.avgScoreSum += row.avg_fraud_score;
      cur.count += 1;
      map.set(row.full_date, cur);
    }
    return Array.from(map.values()).map((d) => ({
      date: d.date,
      flagged: d.flagged,
      avgScore: d.count > 0 ? Number((d.avgScoreSum / d.count).toFixed(2)) : 0,
    }));
  }, [fraudTrends.data]);

  const primaryError = overview.error ?? runs.error ?? warehouse.error;
  const isUnauthenticated = primaryError instanceof ApiError && primaryError.status === 401;
  const isForbidden = primaryError instanceof ApiError && primaryError.status === 403;

  const handleRefreshAll = () => {
    void overview.refetch();
    void runs.refetch();
    void quality.refetch();
    void daily.refetch();
    void monthly.refetch();
    void categories.refetch();
    void fraudTrends.refetch();
    void warehouse.refetch();
    void health.refetch();
  };

  const executeConfirmedAction = () => {
    if (!confirm) return;
    if (confirm.kind === "run") {
      triggerRun.mutate(
        { source: runSource, num_records: runRecords },
        {
          onSuccess: (res) => {
            toast.push({ tone: "info", title: "Pipeline queued", body: `Batch ${res.batch_id}` });
            setConfirm(null);
          },
          onError: (err) => {
            toast.push({
              tone: "error",
              title: "Could not queue pipeline",
              body: err instanceof Error ? err.message : "Request failed",
            });
            setConfirm(null);
          },
        }
      );
    } else if (confirm.kind === "backfill") {
      triggerBackfill.mutate(
        { source: runSource, start_date: backfillStart, end_date: backfillEnd, num_records: runRecords },
        {
          onSuccess: (res) => {
            toast.push({ tone: "info", title: "Backfill queued", body: `Batch ${res.batch_id}` });
            setConfirm(null);
          },
          onError: (err) => {
            toast.push({
              tone: "error",
              title: "Could not queue backfill",
              body: err instanceof Error ? err.message : "Request failed",
            });
            setConfirm(null);
          },
        }
      );
    } else {
      retryBatch.mutate(confirm.batchId, {
        onSuccess: (res) => {
          toast.push({ tone: "info", title: "Retry queued", body: `Batch ${res.batch_id}` });
          setConfirm(null);
        },
        onError: (err) => {
          toast.push({
            tone: "error",
            title: "Retry failed",
            body: err instanceof Error ? err.message : "Request failed",
          });
          setConfirm(null);
        },
      });
    }
  };

  if (isForbidden) {
    return (
      <GlassCard className="mx-auto max-w-xl p-6 text-center">
        <ShieldAlert className="mx-auto mb-3 h-7 w-7 text-amber-500" />
        <h2 className="text-base font-semibold text-ink-1">Administrator Privileges Required</h2>
        <p className="mt-1 text-xs text-ink-3">
          Data Engineering warehouse analytics and pipeline triggers are restricted to administrators (HTTP 403).
        </p>
      </GlassCard>
    );
  }

  if (isUnauthenticated) {
    return (
      <GlassCard className="mx-auto max-w-xl p-6 text-center">
        <ShieldAlert className="mx-auto mb-3 h-7 w-7 text-danger" />
        <h2 className="text-base font-semibold text-ink-1">Authentication Required</h2>
        <p className="mt-1 text-xs text-ink-3">
          Your session is unauthorized or expired. Please sign in again to access Data Engineering telemetry.
        </p>
      </GlassCard>
    );
  }

  if (primaryError) {
    return (
      <GlassCard className="mx-auto max-w-xl p-6 text-center">
        <XCircle className="mx-auto mb-3 h-7 w-7 text-danger" />
        <h2 className="text-base font-semibold text-ink-1">Unable to load Data Engineering metrics</h2>
        <p className="mt-1 text-xs text-ink-3">
          {primaryError instanceof Error ? primaryError.message : "Unexpected backend error"}
        </p>
        <button type="button" onClick={handleRefreshAll} className="btn-ghost mt-4 inline-flex items-center gap-2">
          <RefreshCw className="h-3.5 w-3.5" /> Retry
        </button>
      </GlassCard>
    );
  }

  const ov = overview.data;
  const q = quality.data;
  const wh = warehouse.data;
  const h = health.data;
  const isBusy = triggerRun.isPending || triggerBackfill.isPending || retryBatch.isPending;

  return (
    <motion.div variants={container} initial="hidden" animate="show" className="space-y-5">
      {/* Temporary Phase 1 / 1.1 Execution Boundary Notice */}
      <motion.div
        variants={item}
        role="note"
        className="flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-ink-2"
      >
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
        <span>
          <strong className="text-ink-1">Execution boundary:</strong> Lean API/worker deployments set{" "}
          <code className="num text-[11px]">DE_EXECUTION_ENABLED=false</code> (pipeline triggers return HTTP 503). Run ETL
          jobs through the isolated <code className="text-[11px]">data-engineering</code> profile until the Phase 7
          boundary redesign.
        </span>
      </motion.div>
      {/* Header & Controls */}
      <motion.div variants={item} className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-lg font-semibold tracking-tight text-ink-1">Medallion Lakehouse &amp; Warehouse</h2>
            {h && (
              <span
                className={clsx(
                  "inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider",
                  h.status === "healthy"
                    ? "border-emerald/30 bg-emerald/10 text-emerald"
                    : "border-amber-400/30 bg-amber-400/10 text-amber-400"
                )}
              >
                <span className={clsx("h-1.5 w-1.5 rounded-full", h.status === "healthy" ? "bg-emerald" : "bg-amber-400")} />
                {h.status}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-xs text-ink-3">
            Bronze → Silver → Quality Quarantine → Gold &amp; PostgreSQL Star Schema
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={handleRefreshAll} className="btn-ghost inline-flex items-center gap-1.5 text-xs">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => setConfirm({ kind: "backfill" })}
            className="btn-ghost inline-flex items-center gap-1.5 text-xs"
          >
            <History className="h-3.5 w-3.5" /> Historical Backfill
          </button>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => setConfirm({ kind: "run" })}
            className="inline-flex items-center gap-1.5 rounded-md border border-emerald/40 bg-emerald/15 px-3 py-1.5 text-xs font-semibold text-emerald transition-colors hover:bg-emerald/25 disabled:opacity-50"
          >
            {isBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            Run Pipeline
          </button>
        </div>
      </motion.div>

      {/* Empty State Banner when no runs exist */}
      {!overview.isPending && ov && !ov.has_runs && (
        <GlassCard variants={item} className="p-6 text-center">
          <Database className="mx-auto mb-2.5 h-6 w-6 text-ink-3" />
          <h3 className="text-sm font-semibold text-ink-1">No pipeline executions recorded yet</h3>
          <p className="mx-auto mt-1 max-w-md text-xs text-ink-3">
            Trigger a local synthetic or PostgreSQL read-only ETL run to populate Bronze, Silver, Gold, and the Star Schema warehouse.
          </p>
        </GlassCard>
      )}

      {/* A. Pipeline Overview KPI Strip */}
      <motion.div variants={item} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {overview.isPending ? (
          Array.from({ length: 4 }).map((_, idx) => <Skeleton key={idx} className="h-24" />)
        ) : (
          <>
            <GlassCard className="p-4">
              <p className="label flex items-center justify-between">
                <span>Pipeline Status</span>
                <Activity className="h-3.5 w-3.5 text-emerald" />
              </p>
              <p className="num mt-2 text-xl font-bold text-ink-1">
                {ov?.latest_run?.execution_status ?? "IDLE"}
              </p>
              <p className="mt-1.5 truncate text-[11px] text-ink-3">
                {ov?.last_successful_run?.end_time
                  ? `Last OK: ${formatWhen(ov.last_successful_run.end_time)}`
                  : "No completed runs"}
              </p>
            </GlassCard>

            <GlassCard className="p-4">
              <p className="label flex items-center justify-between">
                <span>Records Processed</span>
                <Layers className="h-3.5 w-3.5 text-ink-3" />
              </p>
              <p className="num mt-2 text-xl font-bold text-ink-1">
                {(ov?.total_records_processed ?? 0).toLocaleString()}
              </p>
              <p className="num mt-1.5 text-[11px] text-ink-3">
                Valid {(ov?.total_valid_records ?? 0).toLocaleString()} · Rejected {(ov?.total_rejected_records ?? 0).toLocaleString()}
              </p>
            </GlassCard>

            <GlassCard className="p-4">
              <p className="label flex items-center justify-between">
                <span>Data Quality Score</span>
                <ShieldCheck className="h-3.5 w-3.5 text-emerald" />
              </p>
              <p className="num mt-2 text-xl font-bold text-emerald">
                {ov?.latest_quality_score != null ? `${ov.latest_quality_score.toFixed(2)}%` : "—"}
              </p>
              <p className="num mt-1.5 text-[11px] text-ink-3">
                Duration: {ov?.latest_run ? `${ov.latest_run.execution_duration.toFixed(1)}s` : "—"}
              </p>
            </GlassCard>

            <GlassCard className="p-4">
              <p className="label flex items-center justify-between">
                <span>Failed Batches</span>
                <AlertTriangle className={clsx("h-3.5 w-3.5", (ov?.failed_batches ?? 0) > 0 ? "text-danger" : "text-ink-3")} />
              </p>
              <p className={clsx("num mt-2 text-xl font-bold", (ov?.failed_batches ?? 0) > 0 ? "text-danger" : "text-ink-1")}>
                {ov?.failed_batches ?? 0}
              </p>
              <p className="num mt-1.5 text-[11px] text-ink-3">
                Total runs: {ov?.total_runs ?? 0}
              </p>
            </GlassCard>
          </>
        )}
      </motion.div>

      {/* B & C. Processing Analytics + Fraud Trends */}
      <div className="grid gap-4 lg:grid-cols-2">
        <GlassCard variants={item} className="p-5">
          <h3 className="label mb-3">Daily Transaction Volume</h3>
          {daily.isPending ? (
            <Skeleton className="h-[220px]" />
          ) : !daily.data?.length ? (
            <EmptyNote text="No daily warehouse aggregates available yet." />
          ) : (
            <div className="h-[220px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={daily.data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke={GRID} />
                  <XAxis dataKey="full_date" {...AXIS} />
                  <YAxis {...AXIS} tickFormatter={formatCompactINR} width={52} />
                  <Tooltip
                    content={
                      <ChartTooltip
                        rows={(e) => ({
                          name: e.dataKey === "total_expense" ? "Expense" : "Income",
                          value: formatINR(Number(e.value)),
                          color: e.dataKey === "total_expense" ? "#F59E0B" : "#10B981",
                        })}
                      />
                    }
                  />
                  <Area type="monotone" dataKey="total_income" stroke="#10B981" fill="#10B981" fillOpacity={0.12} strokeWidth={1.75} />
                  <Area type="monotone" dataKey="total_expense" stroke="#F59E0B" fill="#F59E0B" fillOpacity={0.12} strokeWidth={1.75} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </GlassCard>

        <GlassCard variants={item} className="p-5">
          <h3 className="label mb-3">Fraud Flag Trends (Daily)</h3>
          {fraudTrends.isPending ? (
            <Skeleton className="h-[220px]" />
          ) : !dailyFraudSeries.length ? (
            <EmptyNote text="No fraud trend records available yet." />
          ) : (
            <div className="h-[220px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={dailyFraudSeries} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke={GRID} />
                  <XAxis dataKey="date" {...AXIS} />
                  <YAxis {...AXIS} width={36} />
                  <Tooltip
                    content={
                      <ChartTooltip
                        rows={(e) => ({
                          name: "Flagged Txns",
                          value: String(e.value),
                          color: "#EF4444",
                        })}
                      />
                    }
                  />
                  <Bar dataKey="flagged" fill="#EF4444" radius={[4, 4, 0, 0]} maxBarSize={20} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </GlassCard>
      </div>

      {/* Category Spending + Monthly Volume */}
      <div className="grid gap-4 lg:grid-cols-2">
        <GlassCard variants={item} className="p-5">
          <h3 className="label mb-3">Category-Wise Spending (Warehouse)</h3>
          {categories.isPending ? (
            <Skeleton className="h-48" />
          ) : !categories.data?.length ? (
            <EmptyNote text="No category aggregates available yet." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[10px] uppercase tracking-wider text-ink-3">
                  <tr>
                    <th className="py-2 pr-3">Category</th>
                    <th className="py-2 pr-3 text-right">Txns</th>
                    <th className="py-2 pr-3 text-right">Net Amount</th>
                    <th className="py-2 pr-3 text-right">Flagged</th>
                    <th className="py-2 text-right">Share</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/60">
                  {categories.data.map((c) => (
                    <tr key={c.category_name} className="hover:bg-surface/60">
                      <td className="py-2 pr-3 font-medium text-ink-1">{c.category_name}</td>
                      <td className="num py-2 pr-3 text-right text-ink-2">{c.transaction_count.toLocaleString()}</td>
                      <td className="num py-2 pr-3 text-right text-ink-1">{formatINR(c.net_amount)}</td>
                      <td className={clsx("num py-2 pr-3 text-right", c.flagged_count > 0 ? "text-danger" : "text-ink-3")}>
                        {c.flagged_count}
                      </td>
                      <td className="num py-2 text-right text-ink-3">{c.share_pct.toFixed(1)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </GlassCard>

        <GlassCard variants={item} className="p-5">
          <h3 className="label mb-3">Monthly Aggregates &amp; Star Schema Summary</h3>
          {monthly.isPending || warehouse.isPending ? (
            <Skeleton className="h-48" />
          ) : (
            <div className="space-y-4">
              {wh && (
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
                  {[
                    ["Fact Rows", wh.total_fact_rows],
                    ["Users Dim", wh.dim_users],
                    ["Dates Dim", wh.dim_dates],
                    ["Categories", wh.dim_categories],
                    ["Merchants", wh.dim_merchants],
                  ].map(([label, val]) => (
                    <div key={String(label)} className="rounded-md border border-border bg-void px-3 py-2">
                      <p className="text-[10px] uppercase tracking-wider text-ink-3">{label}</p>
                      <p className="num mt-0.5 text-sm font-semibold text-ink-1">{Number(val).toLocaleString()}</p>
                    </div>
                  ))}
                </div>
              )}
              {!monthly.data?.length ? (
                <EmptyNote text="No monthly warehouse aggregates available yet." />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border text-[10px] uppercase tracking-wider text-ink-3">
                      <tr>
                        <th className="py-2 pr-3">Month</th>
                        <th className="py-2 pr-3 text-right">Txns</th>
                        <th className="py-2 pr-3 text-right">Users</th>
                        <th className="py-2 pr-3 text-right">Expense</th>
                        <th className="py-2 text-right">Avg Risk</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/60">
                      {monthly.data.map((m) => (
                        <tr key={m.year_month} className="hover:bg-surface/60">
                          <td className="num py-2 pr-3 font-medium text-ink-1">{m.year_month}</td>
                          <td className="num py-2 pr-3 text-right text-ink-2">{m.transaction_count.toLocaleString()}</td>
                          <td className="num py-2 pr-3 text-right text-ink-2">{m.active_users.toLocaleString()}</td>
                          <td className="num py-2 pr-3 text-right text-ink-1">{formatINR(m.total_expense)}</td>
                          <td className="num py-2 text-right text-ink-3">{m.avg_fraud_score.toFixed(2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </GlassCard>
      </div>

      {/* D. Data Quality Report */}
      <GlassCard variants={item} className="p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="label">Data Quality &amp; Quarantine Report</h3>
          {q && (
            <span className="num text-[11px] text-ink-3">
              Batch: {q.batch_id} · Formula: <code>{q.quality_score_formula}</code>
            </span>
          )}
        </div>
        {quality.isPending ? (
          <Skeleton className="h-28" />
        ) : !q ? (
          <EmptyNote text="No data quality report recorded yet." />
        ) : (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-5">
              {[
                ["Quality Score", `${q.quality_score.toFixed(2)}%`, "text-emerald"],
                ["Total Extracted", q.total_records.toLocaleString(), "text-ink-1"],
                ["Valid Records", q.valid_records.toLocaleString(), "text-emerald"],
                ["Rejected (Quarantined)", q.rejected_records.toLocaleString(), "text-danger"],
                ["Duplicates Removed", q.duplicate_records.toLocaleString(), "text-amber-400"],
              ].map(([k, v, cls]) => (
                <div key={String(k)} className="rounded-md border border-border bg-void px-3 py-2.5">
                  <p className="text-[10px] uppercase tracking-wider text-ink-3">{k}</p>
                  <p className={clsx("num mt-1 text-base font-semibold", cls)}>{v}</p>
                </div>
              ))}
            </div>
            {Object.keys(q.rule_failure_counts).length > 0 && (
              <div className="flex flex-wrap gap-2 pt-1">
                {Object.entries(q.rule_failure_counts).map(([rule, cnt]) => (
                  <span key={rule} className="num rounded border border-danger/25 bg-danger/5 px-2.5 py-1 text-[11px] text-danger">
                    {rule}: {cnt}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </GlassCard>

      {/* E. Pipeline Execution Monitoring */}
      <GlassCard variants={item} className="p-5">
        <h3 className="label mb-3 flex items-center gap-2">
          <Clock className="h-3.5 w-3.5 text-ink-3" /> Pipeline Execution History
        </h3>
        {runs.isPending ? (
          <Skeleton className="h-40" />
        ) : !runs.data?.length ? (
          <EmptyNote text="No pipeline runs recorded yet." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border text-[10px] uppercase tracking-wider text-ink-3">
                <tr>
                  <th className="py-2 pr-3">Batch ID</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Env</th>
                  <th className="py-2 pr-3 text-right">Processed</th>
                  <th className="py-2 pr-3 text-right">Rejected</th>
                  <th className="py-2 pr-3 text-right">Duration</th>
                  <th className="py-2 pr-3">Started</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {runs.data.map((r) => (
                  <tr key={r.pipeline_run_id} className="hover:bg-surface/60">
                    <td className="num py-2.5 pr-3 font-medium text-ink-1">
                      <div>{r.batch_id}</div>
                      {r.error_message && <p className="mt-0.5 max-w-xs truncate text-[11px] text-danger">{r.error_message}</p>}
                    </td>
                    <td className="py-2.5 pr-3">
                      <span className={clsx("inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px] font-semibold", STATUS_BADGE[r.execution_status] ?? STATUS_BADGE.QUEUED)}>
                        {r.execution_status === "COMPLETED" && <CheckCircle2 className="h-3 w-3" />}
                        {r.execution_status}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 text-ink-3">{r.execution_environment}</td>
                    <td className="num py-2.5 pr-3 text-right text-ink-2">{r.records_processed.toLocaleString()}</td>
                    <td className="num py-2.5 pr-3 text-right text-ink-3">{r.records_rejected.toLocaleString()}</td>
                    <td className="num py-2.5 pr-3 text-right text-ink-2">{r.execution_duration.toFixed(1)}s</td>
                    <td className="num py-2.5 pr-3 text-ink-3">{formatWhen(r.start_time)}</td>
                    <td className="py-2.5 text-right">
                      {r.execution_status === "FAILED" ? (
                        <button
                          type="button"
                          onClick={() => setConfirm({ kind: "retry", batchId: r.batch_id })}
                          className="inline-flex items-center gap-1 rounded border border-amber-400/30 bg-amber-400/10 px-2 py-1 text-[11px] font-semibold text-amber-400 hover:bg-amber-400/20"
                        >
                          <RotateCcw className="h-3 w-3" /> Retry
                        </button>
                      ) : (
                        <span className="text-[11px] text-ink-4">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassCard>

      {/* Confirmation Modal */}
      {confirm && (
        <div role="dialog" aria-modal="true" aria-label="Confirm Pipeline Action" className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-lg border border-border bg-card p-5">
            <h3 className="text-sm font-semibold text-ink-1">
              {confirm.kind === "run" && "Confirm Pipeline Execution"}
              {confirm.kind === "backfill" && "Confirm Historical Backfill"}
              {confirm.kind === "retry" && `Confirm Retry for ${confirm.batchId}`}
            </h3>
            <p className="mt-1 text-xs text-ink-3">
              {confirm.kind === "retry"
                ? "This will reprocess the existing Bronze batch idempotently via Celery."
                : "This dispatches an asynchronous PySpark Medallion ETL job on the Celery worker."}
            </p>

            {confirm.kind !== "retry" && (
              <div className="mt-4 space-y-3 text-xs">
                <label className="block">
                  <span className="label mb-1 block">Source</span>
                  <select
                    value={runSource}
                    onChange={(e) => setRunSource(e.target.value as "synthetic" | "postgres")}
                    className="w-full rounded-md border border-border bg-void px-3 py-1.5 text-ink-1"
                  >
                    <option value="synthetic">Synthetic Financial Dataset</option>
                    <option value="postgres">FinMind PostgreSQL (Read-Only)</option>
                  </select>
                </label>
                <label className="block">
                  <span className="label mb-1 block">Record Limit</span>
                  <input
                    type="number"
                    min={100}
                    max={250000}
                    value={runRecords}
                    onChange={(e) => setRunRecords(Number(e.target.value))}
                    className="num w-full rounded-md border border-border bg-void px-3 py-1.5 text-ink-1"
                  />
                </label>
                {confirm.kind === "backfill" && (
                  <div className="grid grid-cols-2 gap-2">
                    <label className="block">
                      <span className="label mb-1 block">Start Date</span>
                      <input
                        type="date"
                        value={backfillStart}
                        onChange={(e) => setBackfillStart(e.target.value)}
                        className="num w-full rounded-md border border-border bg-void px-3 py-1.5 text-ink-1"
                      />
                    </label>
                    <label className="block">
                      <span className="label mb-1 block">End Date</span>
                      <input
                        type="date"
                        value={backfillEnd}
                        onChange={(e) => setBackfillEnd(e.target.value)}
                        className="num w-full rounded-md border border-border bg-void px-3 py-1.5 text-ink-1"
                      />
                    </label>
                  </div>
                )}
              </div>
            )}

            <div className="mt-5 flex justify-end gap-2">
              <button type="button" onClick={() => setConfirm(null)} className="btn-ghost text-xs">
                Cancel
              </button>
              <button
                type="button"
                disabled={isBusy}
                onClick={executeConfirmedAction}
                className="inline-flex items-center gap-1.5 rounded-md border border-emerald/40 bg-emerald/15 px-3 py-1.5 text-xs font-semibold text-emerald hover:bg-emerald/25 disabled:opacity-50"
              >
                {isBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Confirm &amp; Queue
              </button>
            </div>
          </div>
        </div>
      )}
    </motion.div>
  );
}
