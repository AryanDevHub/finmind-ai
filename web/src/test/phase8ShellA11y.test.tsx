import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { AIIntelligenceView } from "@/components/AIIntelligenceView";
import { RiskFeedbackPanel } from "@/components/RiskFeedbackPanel";
import { Sidebar } from "@/components/Sidebar";
import { RouteFallback } from "@/components/ui/RouteFallback";
import { ToastProvider } from "@/components/ui/Toast";
import { AuthProvider } from "@/lib/auth";
import { ThemeProvider } from "@/lib/theme";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>{ui}</AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}

describe("Phase 8 shell, RBAC visibility & accessibility", () => {
  it("hides admin-only Data Ops navigation from ordinary users", () => {
    const go = vi.fn();
    wrap(<Sidebar route="dashboard" onNavigate={go} isAdmin={false} />);
    expect(screen.queryByRole("button", { name: "Data Ops" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Overview" }).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByRole("button", { name: "Activity" }).length).toBeGreaterThanOrEqual(1);
  });

  it("shows Data Ops navigation to authorized administrators", () => {
    const go = vi.fn();
    wrap(<Sidebar route="data-engineering" onNavigate={go} isAdmin={true} />);
    const buttons = screen.getAllByRole("button", { name: /Data Ops/i });
    expect(buttons.length).toBeGreaterThanOrEqual(1);
    expect(buttons[0]).toHaveAttribute("aria-current", "page");
  });

  it("provides accessible mobile navigation buttons with active page state", async () => {
    const user = userEvent.setup();
    const go = vi.fn();
    wrap(<Sidebar route="budgets" onNavigate={go} isAdmin={false} />);
    const mobileNav = screen.getByRole("navigation", { name: "Primary Mobile" });
    expect(mobileNav).toBeInTheDocument();
    const budgetBtns = screen.getAllByRole("button", { name: "Budgets" });
    await user.click(budgetBtns[0]!);
    expect(go).toHaveBeenCalledWith("budgets");
  });

  it("announces lazy route loading states via ARIA status landmark", () => {
    render(<RouteFallback label="Loading Planning" />);
    const status = screen.getByRole("status", { name: "Loading Planning" });
    expect(status).toHaveAttribute("aria-live", "polite");
  });

  it("renders honest advisory disclaimer and feedback controls in RiskFeedbackPanel", () => {
    wrap(<RiskFeedbackPanel transactionId="tx-1" modelVersion="a5c138cbc1af" riskLevel="HIGH" />);
    expect(screen.getByText(/NOT confirmed fraud/i)).toBeInTheDocument();
    expect(screen.getByText(/model a5c138cbc1af/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Recognized" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "False Alert" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Needs Review" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Unrecognized" })).toBeInTheDocument();
  });

  it("isolates Guest Demo Mode in dedicated AI Intelligence workspace honestly", async () => {
    const user = userEvent.setup();
    wrap(<AIIntelligenceView isGuest={true} transactions={[]} />);
    expect(screen.getByText(/Synthetic Guest Mode/i)).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /FY 2026-27 \(requires review\)/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Total spending this month" }));
    expect(screen.getByText(/Guest Demo Mode is isolated from the live backend/i)).toBeInTheDocument();
  });
});
