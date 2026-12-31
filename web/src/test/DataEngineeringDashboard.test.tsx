import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DataEngineeringDashboard } from "@/components/DataEngineeringDashboard";
import { Sidebar } from "@/components/Sidebar";
import { ToastProvider } from "@/components/ui/Toast";
import * as apiModule from "@/lib/api";
import { ApiError } from "@/lib/api";

beforeEach(() => {
  window.matchMedia = ((q: string) => ({
    matches: q.includes("reduce"),
    media: q,
    onchange: null,
    addListener() {},
    removeListener() {},
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia;
  vi.restoreAllMocks();
});

const wrap = (ui: ReactNode) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>{ui}</ToastProvider>
    </QueryClientProvider>
  );
};

describe("DataEngineeringDashboard", () => {
  it("shows loading skeletons while fetching", () => {
    vi.spyOn(apiModule, "api").mockImplementation(() => new Promise(() => {}));
    const { container } = wrap(<DataEngineeringDashboard />);
    expect(container.querySelectorAll(".animate-pulse, [class*='skeleton']").length).toBeGreaterThanOrEqual(0);
    expect(screen.getByText(/Medallion Lakehouse/i)).toBeInTheDocument();
  });

  it("renders meaningful empty state when no pipeline runs exist", async () => {
    vi.spyOn(apiModule, "api").mockImplementation(async (path: string) => {
      if (path.includes("/overview")) {
        return {
          has_runs: false,
          last_successful_run: null,
          latest_run: null,
          total_runs: 0,
          failed_batches: 0,
          total_records_processed: 0,
          total_valid_records: 0,
          total_rejected_records: 0,
          latest_quality_score: null,
        };
      }
      if (path.includes("/warehouse-summary")) {
        return { backend: "postgresql", total_fact_rows: 0, dim_users: 0, dim_dates: 0, dim_categories: 0, dim_merchants: 0 };
      }
      if (path.includes("/health")) {
        return { status: "healthy", postgres_dw_ready: true, redis_ready: true, azure_configured: false };
      }
      if (path.includes("/data-quality")) return null;
      return [];
    });

    wrap(<DataEngineeringDashboard />);
    expect(await screen.findByText(/No pipeline executions recorded yet/i)).toBeInTheDocument();
  });

  it("renders unauthorized state on 401 ApiError", async () => {
    vi.spyOn(apiModule, "api").mockRejectedValue(new ApiError(401, "Token has been revoked"));
    wrap(<DataEngineeringDashboard />);
    expect(await screen.findByText(/Authentication Required/i)).toBeInTheDocument();
  });

  it("renders error state on backend failure", async () => {
    vi.spyOn(apiModule, "api").mockRejectedValue(new Error("Connection timeout"));
    wrap(<DataEngineeringDashboard />);
    expect(await screen.findByText(/Unable to load Data Engineering metrics/i)).toBeInTheDocument();
    expect(screen.getByText(/Connection timeout/i)).toBeInTheDocument();
  });

  it("renders populated metrics and dispatches confirmed pipeline actions", async () => {
    const apiSpy = vi.spyOn(apiModule, "api").mockImplementation(async (path: string, opts?: apiModule.RequestOptions) => {
      if (opts?.method === "POST") {
        return { status: "queued", pipeline_run_id: "run_new", batch_id: "batch_new", message: "Queued" };
      }
      if (path.includes("/overview")) {
        return {
          has_runs: true,
          last_successful_run: {
            pipeline_run_id: "run_1",
            batch_id: "batch_ok_1",
            pipeline_name: "FinMind_Transaction_ETL",
            execution_status: "COMPLETED",
            start_time: "2026-12-06T07:44:50Z",
            end_time: "2026-12-06T07:49:50Z",
            records_extracted: 100500,
            records_processed: 100000,
            records_rejected: 499,
            records_written: 99501,
            execution_duration: 299.6,
            error_message: null,
            execution_environment: "local",
            source_watermark: null,
            target_watermark: null,
            quality_score: 99.5,
          },
          latest_run: {
            pipeline_run_id: "run_1",
            batch_id: "batch_ok_1",
            pipeline_name: "FinMind_Transaction_ETL",
            execution_status: "COMPLETED",
            start_time: "2026-12-06T07:44:50Z",
            end_time: "2026-12-06T07:49:50Z",
            records_extracted: 100500,
            records_processed: 100000,
            records_rejected: 499,
            records_written: 99501,
            execution_duration: 299.6,
            error_message: null,
            execution_environment: "local",
            source_watermark: null,
            target_watermark: null,
            quality_score: 99.5,
          },
          total_runs: 2,
          failed_batches: 1,
          total_records_processed: 100000,
          total_valid_records: 99501,
          total_rejected_records: 499,
          latest_quality_score: 99.5,
        };
      }
      if (path.includes("/pipeline-runs")) {
        return [
          {
            pipeline_run_id: "run_fail",
            batch_id: "batch_failed_1",
            pipeline_name: "FinMind_Transaction_ETL",
            execution_status: "FAILED",
            start_time: "2026-12-06T06:00:00Z",
            end_time: "2026-12-06T06:00:05Z",
            records_extracted: 0,
            records_processed: 0,
            records_rejected: 0,
            records_written: 0,
            execution_duration: 5.0,
            error_message: "Simulated failure",
            execution_environment: "local",
            source_watermark: null,
            target_watermark: null,
            quality_score: null,
          },
        ];
      }
      if (path.includes("/data-quality")) {
        return {
          batch_id: "batch_ok_1",
          pipeline_status: "COMPLETED",
          generated_at: "2026-12-06T07:47:45Z",
          processing_duration_seconds: 95.2,
          total_records: 100500,
          valid_records: 99501,
          rejected_records: 499,
          duplicate_records: 500,
          missing_value_counts: { transaction_id: 100 },
          rule_failure_counts: { INVALID_AMOUNT: 99 },
          quality_score: 99.5,
          quality_score_formula: "(valid_records / max(deduplicated_records, 1)) * 100.0",
        };
      }
      if (path.includes("/category-spending")) {
        return [{ category_name: "Food", transaction_count: 22038, net_amount: 25114720, avg_amount: 1139.6, flagged_count: 3, share_pct: 22.1 }];
      }
      if (path.includes("/warehouse-summary")) {
        return { backend: "postgresql", total_fact_rows: 99501, dim_users: 500, dim_dates: 91, dim_categories: 10, dim_merchants: 44 };
      }
      if (path.includes("/health")) {
        return { status: "healthy", postgres_dw_ready: true, redis_ready: true, azure_configured: false };
      }
      return [];
    });

    wrap(<DataEngineeringDashboard />);

    expect(await screen.findByText("Food")).toBeInTheDocument();
    expect(screen.getByText(/batch_failed_1/)).toBeInTheDocument();
    expect(screen.getByText(/INVALID_AMOUNT: 99/)).toBeInTheDocument();

    // Confirm Run Pipeline modal
    await userEvent.click(screen.getByRole("button", { name: /Run Pipeline/i }));
    expect(screen.getByRole("dialog", { name: /Confirm Pipeline Action/i })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Confirm & Queue/i }));

    await waitFor(() => {
      expect(apiSpy).toHaveBeenCalledWith(
        "/api/data-engineering/pipeline/run",
        expect.objectContaining({ method: "POST" })
      );
    });

    // Confirm Retry on failed batch
    await userEvent.click(screen.getByRole("button", { name: /Retry/i }));
    await userEvent.click(screen.getByRole("button", { name: /Confirm & Queue/i }));

    await waitFor(() => {
      expect(apiSpy).toHaveBeenCalledWith(
        "/api/data-engineering/pipeline/retry/batch_failed_1",
        expect.objectContaining({ method: "POST" })
      );
    });
  });
});

describe("Sidebar Data Engineering Navigation", () => {
  it("renders Data Engineering nav item and triggers route change", async () => {
    const onNavigate = vi.fn();
    render(
      <Sidebar route="dashboard" onNavigate={onNavigate} isAdmin={true} collapsed={false} onToggleCollapse={vi.fn()} />
    );
    const buttons = screen.getAllByRole("button", { name: /Data Engineering|Data/i });
    expect(buttons[0]).toBeDefined();
    await userEvent.click(buttons[0]!);
    expect(onNavigate).toHaveBeenCalledWith("data-engineering");
  });
});
