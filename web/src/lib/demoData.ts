/**
 * demoData.ts — Stateful in-memory demo store for "Login as Guest" mode.
 * Realistic Indian corporate professional spending + data-aware AI Advisor.
 */
import { answerCaAdvisor, isCaOrTaxQuery } from "./caAdvisor";
import type {
  AddTransactionResult,
  AnomalyReport,
  Budget,
  Category,
  CategorySpendingMetric,
  ChatResponse,
  DailyTransactionMetric,
  DataQualityReport,
  DEHealth,
  DEOverview,
  ForecastResponse,
  FraudTrendMetric,
  MonthlyTransactionMetric,
  NewTransaction,
  PipelineRun,
  PipelineTriggerResponse,
  RiskLevel,
  RiskPreview,
  SHAPValue,
  Transaction,
  User,
  WarehouseSummary,
} from "@/types";
import type { BankConnection } from "@/types/bank";

export const GUEST_USER: User = {
  id: "00000000-0000-4000-8000-000000000001",
  username: "Rohan (Guest)",
  email: "rohan.demo@finmind.ai",
};

const dayAgo = (days: number, hour = 13, min = 20): string => {
  const d = new Date();
  d.setDate(d.getDate() - days);
  d.setHours(hour, min, 0, 0);
  return d.toISOString();
};

const currentMonth = (): string => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
};

function initialTransactions(): Transaction[] {
  return [
    {
      id: "demo-tx-1",
      description: "Monthly Salary Credit · TechCorp India",
      merchant: "TechCorp Payroll",
      amount: 135000,
      category: "Salary",
      transaction_type: "income",
      occurred_at: dayAgo(2, 10, 0),
      fraud_score: 0,
      risk_level: "LOW",
      is_flagged: false,
      fraud_factors: null,
      is_anomaly: false,
      source: "bank_sync",
    },
    {
      id: "demo-tx-2",
      description: "Unknown Overseas POS · Card Probe",
      merchant: "Unverified Merchant EU",
      amount: 19499,
      category: "Shopping",
      transaction_type: "expense",
      occurred_at: dayAgo(1, 2, 14),
      fraud_score: 91.8,
      risk_level: "CRITICAL",
      is_flagged: true,
      is_anomaly: true,
      source: "bank_sync",
      fraud_factors: [
        { feature: "tx_count_5m", label: "Transactions in last 5 minutes", value: 4, contribution: 1.82, direction: "increases_risk" },
        { feature: "hour", label: "Hour of day", value: 2, contribution: 1.14, direction: "increases_risk" },
        { feature: "amount_to_avg_ratio", label: "Amount vs your usual spend", value: 5.9, contribution: 0.92, direction: "increases_risk" },
      ],
    },
    {
      id: "demo-tx-3",
      description: "Apartment Rent · Koramangala 2BHK",
      merchant: "NoBroker Pay",
      amount: 28000,
      category: "Bills",
      transaction_type: "expense",
      occurred_at: dayAgo(3, 11, 5),
      fraud_score: 2.1,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Bills", label: "Category is Bills", value: 1, contribution: -0.82, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 11, contribution: -0.35, direction: "decreases_risk" },
        { feature: "tx_count_5m", label: "Transactions in last 5 minutes", value: 1, contribution: -0.24, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-4",
      description: "Swiggy Office Lunch Bowl",
      merchant: "Swiggy",
      amount: 420,
      category: "Food",
      transaction_type: "expense",
      occurred_at: dayAgo(0, 13, 25),
      fraud_score: 2.4,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "amount_to_avg_ratio", label: "Amount vs your usual spend", value: 0.25, contribution: -0.74, direction: "decreases_risk" },
        { feature: "cat_Food", label: "Category is Food", value: 1, contribution: -0.41, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 13, contribution: -0.19, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-5",
      description: "Third Wave Coffee · Client Catchup",
      merchant: "Third Wave Coffee",
      amount: 580,
      category: "Food",
      transaction_type: "expense",
      occurred_at: dayAgo(1, 16, 40),
      fraud_score: 3.1,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Food", label: "Category is Food", value: 1, contribution: -0.58, direction: "decreases_risk" },
        { feature: "amount", label: "Transaction amount", value: 580, contribution: -0.42, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 16, contribution: -0.15, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-6",
      description: "Zepto Weekly Groceries & Milk",
      merchant: "Zepto",
      amount: 1890,
      category: "Food",
      transaction_type: "expense",
      occurred_at: dayAgo(2, 20, 10),
      fraud_score: 3.8,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Food", label: "Category is Food", value: 1, contribution: -0.52, direction: "decreases_risk" },
        { feature: "amount_to_avg_ratio", label: "Amount vs your usual spend", value: 0.72, contribution: -0.34, direction: "decreases_risk" },
        { feature: "tx_count_5m", label: "Transactions in last 5 minutes", value: 1, contribution: -0.18, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-7",
      description: "Uber Premier · Tech Park Commute",
      merchant: "Uber India",
      amount: 460,
      category: "Transport",
      transaction_type: "expense",
      occurred_at: dayAgo(1, 9, 15),
      fraud_score: 2.8,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Transport", label: "Category is Transport", value: 1, contribution: -0.61, direction: "decreases_risk" },
        { feature: "amount", label: "Transaction amount", value: 460, contribution: -0.38, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 9, contribution: -0.14, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-8",
      description: "Flipkart · Sony Noise Cancelling Headphones",
      merchant: "Flipkart",
      amount: 11499,
      category: "Shopping",
      transaction_type: "expense",
      occurred_at: dayAgo(4, 21, 30),
      fraud_score: 44.2,
      risk_level: "MEDIUM",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "amount", label: "Transaction amount", value: 11499, contribution: 0.68, direction: "increases_risk" },
        { feature: "cat_Shopping", label: "Category is Shopping", value: 1, contribution: 0.25, direction: "increases_risk" },
        { feature: "tx_count_5m", label: "Transactions in last 5 minutes", value: 1, contribution: -0.44, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-9",
      description: "Airtel Black Fiber & Mobile Plan",
      merchant: "Bharti Airtel",
      amount: 1533,
      category: "Bills",
      transaction_type: "expense",
      occurred_at: dayAgo(5, 14, 10),
      fraud_score: 2.2,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Bills", label: "Category is Bills", value: 1, contribution: -0.71, direction: "decreases_risk" },
        { feature: "amount_to_avg_ratio", label: "Amount vs your usual spend", value: 0.48, contribution: -0.42, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 14, contribution: -0.18, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-10",
      description: "BESCOM Electricity Bill",
      merchant: "BESCOM",
      amount: 2140,
      category: "Bills",
      transaction_type: "expense",
      occurred_at: dayAgo(6, 12, 5),
      fraud_score: 2.6,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Bills", label: "Category is Bills", value: 1, contribution: -0.69, direction: "decreases_risk" },
        { feature: "amount", label: "Transaction amount", value: 2140, contribution: -0.31, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 12, contribution: -0.16, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-11",
      description: "IndianOil Fuel Refill",
      merchant: "IndianOil",
      amount: 2650,
      category: "Transport",
      transaction_type: "expense",
      occurred_at: dayAgo(7, 18, 45),
      fraud_score: 5.1,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "manual",
      fraud_factors: [
        { feature: "cat_Transport", label: "Category is Transport", value: 1, contribution: -0.52, direction: "decreases_risk" },
        { feature: "amount", label: "Transaction amount", value: 2650, contribution: -0.24, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 18, contribution: -0.15, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-12",
      description: "Cult.fit Pro Monthly Membership",
      merchant: "Cult.fit",
      amount: 1499,
      category: "Health",
      transaction_type: "expense",
      occurred_at: dayAgo(8, 8, 20),
      fraud_score: 3.4,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Health", label: "Category is Health", value: 1, contribution: -0.55, direction: "decreases_risk" },
        { feature: "amount_to_avg_ratio", label: "Amount vs your usual spend", value: 0.52, contribution: -0.31, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 8, contribution: -0.14, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-13",
      description: "Friday Team Dinner · Toit Brewpub",
      merchant: "Toit Indiranagar",
      amount: 2480,
      category: "Food",
      transaction_type: "expense",
      occurred_at: dayAgo(9, 21, 50),
      fraud_score: 7.8,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Food", label: "Category is Food", value: 1, contribution: -0.49, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 21, contribution: 0.12, direction: "increases_risk" },
        { feature: "amount", label: "Transaction amount", value: 2480, contribution: -0.22, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-14",
      description: "Netflix Ultra HD Subscription",
      merchant: "Netflix",
      amount: 649,
      category: "Entertainment",
      transaction_type: "expense",
      occurred_at: dayAgo(11, 10, 0),
      fraud_score: 1.9,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Entertainment", label: "Category is Entertainment", value: 1, contribution: -0.51, direction: "decreases_risk" },
        { feature: "amount", label: "Transaction amount", value: 649, contribution: -0.39, direction: "decreases_risk" },
        { feature: "tx_count_5m", label: "Transactions in last 5 minutes", value: 1, contribution: -0.19, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-15",
      description: "1mg Annual Health Checkup & Vitamins",
      merchant: "Tata 1mg",
      amount: 1950,
      category: "Health",
      transaction_type: "expense",
      occurred_at: dayAgo(13, 17, 20),
      fraud_score: 4.5,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Health", label: "Category is Health", value: 1, contribution: -0.48, direction: "decreases_risk" },
        { feature: "amount_to_avg_ratio", label: "Amount vs your usual spend", value: 0.65, contribution: -0.22, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 17, contribution: -0.14, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-16",
      description: "Weekend Tech Consulting Payout",
      merchant: "Stripe India",
      amount: 18500,
      category: "Salary",
      transaction_type: "income",
      occurred_at: dayAgo(15, 16, 0),
      fraud_score: 0,
      risk_level: "LOW",
      is_flagged: false,
      fraud_factors: null,
      is_anomaly: false,
      source: "bank_sync",
    },
    {
      id: "demo-tx-17",
      description: "Amazon India · Work Desk Lamp & USB-C Hub",
      merchant: "Amazon",
      amount: 3290,
      category: "Shopping",
      transaction_type: "expense",
      occurred_at: dayAgo(16, 15, 30),
      fraud_score: 9.6,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Shopping", label: "Category is Shopping", value: 1, contribution: 0.14, direction: "increases_risk" },
        { feature: "amount", label: "Transaction amount", value: 3290, contribution: -0.29, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 15, contribution: -0.18, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-18",
      description: "Namma Metro Monthly Pass",
      merchant: "BMRCL Metro",
      amount: 1200,
      category: "Transport",
      transaction_type: "expense",
      occurred_at: dayAgo(18, 8, 55),
      fraud_score: 2.0,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Transport", label: "Category is Transport", value: 1, contribution: -0.62, direction: "decreases_risk" },
        { feature: "amount", label: "Transaction amount", value: 1200, contribution: -0.34, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 8, contribution: -0.16, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-19",
      description: "System Design & AI Engineering Book",
      merchant: "O'Reilly / Amazon",
      amount: 1650,
      category: "Education",
      transaction_type: "expense",
      occurred_at: dayAgo(20, 19, 10),
      fraud_score: 3.3,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Education", label: "Category is Education", value: 1, contribution: -0.45, direction: "decreases_risk" },
        { feature: "amount", label: "Transaction amount", value: 1650, contribution: -0.28, direction: "decreases_risk" },
        { feature: "hour", label: "Hour of day", value: 19, contribution: -0.12, direction: "decreases_risk" },
      ],
    },
    {
      id: "demo-tx-20",
      description: "PVR IMAX Movie & Popcorn",
      merchant: "PVR Cinemas",
      amount: 1380,
      category: "Entertainment",
      transaction_type: "expense",
      occurred_at: dayAgo(22, 20, 30),
      fraud_score: 4.1,
      risk_level: "LOW",
      is_flagged: false,
      is_anomaly: false,
      source: "bank_sync",
      fraud_factors: [
        { feature: "cat_Entertainment", label: "Category is Entertainment", value: 1, contribution: -0.44, direction: "decreases_risk" },
        { feature: "amount", label: "Transaction amount", value: 1380, contribution: -0.28, direction: "decreases_risk" },
        { feature: "tx_count_5m", label: "Transactions in last 5 minutes", value: 1, contribution: -0.19, direction: "decreases_risk" },
      ],
    },
  ];
}

function initialBudgets(): Budget[] {
  const m = currentMonth();
  return [
    { category: "Bills", month: m, limit_amount: 35000, spent_amount: 31673, percent_used: 90.5, over_budget: false },
    { category: "Shopping", month: m, limit_amount: 18000, spent_amount: 34288, percent_used: 190.5, over_budget: true },
    { category: "Food", month: m, limit_amount: 10000, spent_amount: 5370, percent_used: 53.7, over_budget: false },
    { category: "Transport", month: m, limit_amount: 6000, spent_amount: 4310, percent_used: 71.8, over_budget: false },
    { category: "Health", month: m, limit_amount: 5000, spent_amount: 3449, percent_used: 69.0, over_budget: false },
    { category: "Entertainment", month: m, limit_amount: 3500, spent_amount: 2029, percent_used: 58.0, over_budget: false },
  ];
}

function initialConnections(): BankConnection[] {
  return [
    {
      id: "demo-conn-hdfc",
      fip_name: "HDFC Bank · Salary Savings",
      status: "ACTIVE",
      last_synced_at: dayAgo(0, 12, 15),
      consent_expiry: new Date(Date.now() + 180 * 86_400_000).toISOString(),
    },
    {
      id: "demo-conn-icici",
      fip_name: "ICICI Bank · Coral Credit",
      status: "ACTIVE",
      last_synced_at: dayAgo(1, 9, 40),
      consent_expiry: new Date(Date.now() + 150 * 86_400_000).toISOString(),
    },
  ];
}

function scorePreview(amount: number, category: Category, transaction_type: "income" | "expense", description = ""): RiskPreview {
  if (transaction_type === "income") {
    return { fraud_score: 0, risk_level: "LOW", is_flagged: false, risk_factors: [], degraded: false };
  }
  const d = description.toLowerCase();
  const suspiciousKeyword = /\b(unknown|scam|lottery|prize|urgent|crypto|overseas|probe|kyc)\b/.test(d);
  const rawScore =
    amount / 240 +
    (category === "Shopping" ? 12 : 3) +
    (suspiciousKeyword ? 42 : 0) +
    (amount >= 18000 ? 18 : 0);
  const score = Math.min(96.4, Math.max(2.8, Number(rawScore.toFixed(1))));
  const risk_level: RiskLevel = score >= 78 ? "CRITICAL" : score >= 58 ? "HIGH" : score >= 30 ? "MEDIUM" : "LOW";
  const risk_factors: SHAPValue[] = [
    {
      feature: "amount_to_avg_ratio",
      label: "Amount vs your usual spend",
      value: Number((amount / 2800).toFixed(2)),
      contribution: Number((amount >= 10000 ? 1.24 : -0.46).toFixed(2)),
      direction: amount >= 10000 ? "increases_risk" : "decreases_risk",
    },
    {
      feature: suspiciousKeyword ? "tx_count_5m" : `cat_${category}`,
      label: suspiciousKeyword ? "Transactions in last 5 minutes" : `Category is ${category}`,
      value: suspiciousKeyword ? 4 : 1,
      contribution: suspiciousKeyword ? 1.68 : category === "Shopping" ? 0.34 : -0.48,
      direction: suspiciousKeyword || category === "Shopping" ? "increases_risk" : "decreases_risk",
    },
    {
      feature: "hour",
      label: "Hour of day",
      value: new Date().getHours(),
      contribution: suspiciousKeyword ? 0.75 : -0.26,
      direction: suspiciousKeyword ? "increases_risk" : "decreases_risk",
    },
  ];
  return { fraud_score: score, risk_level, is_flagged: score >= 70, risk_factors, degraded: false };
}

/** Smart, data-aware AI Advisor response generator for Guest Demo Mode (inspects all live demo data + chat history). */
function answerDemoChat(
  question: string,
  history: { role: string; content: string }[],
  txs: Transaction[],
  budgets: Budget[],
  conns: BankConnection[]
): ChatResponse {
  const q = question.toLowerCase();
  if (isCaOrTaxQuery(question)) {
    return answerCaAdvisor(question, txs, { isGuest: true });
  }
  const prevContext = history.slice(-4).map((m) => m.content.toLowerCase()).join(" ");
  const expenses = txs.filter((t) => t.transaction_type === "expense");
  const incomes = txs.filter((t) => t.transaction_type === "income");
  const totalIn = incomes.reduce((s, t) => s + t.amount, 0);
  const totalOut = expenses.reduce((s, t) => s + t.amount, 0);
  const net = totalIn - totalOut;
  const savingsPct = totalIn > 0 ? ((net / totalIn) * 100).toFixed(1) : "0.0";
  const flagged = txs.filter((t) => t.is_flagged);
  const flaggedTotal = flagged.reduce((s, f) => s + f.amount, 0);

  const byCat = new Map<string, { count: number; total: number }>();
  for (const e of expenses) {
    const cur = byCat.get(e.category) ?? { count: 0, total: 0 };
    cur.count += 1;
    cur.total += e.amount;
    byCat.set(e.category, cur);
  }
  const catRows = [...byCat.entries()]
    .map(([cat, v]) => ({ cat, ...v }))
    .sort((a, b) => b.total - a.total);

  const wantsList = /\b(all|list|show|tell|every|breakdown|each|details)\b/.test(q);
  const wantsMost = /\b(most|highest|top|max|biggest|largest|expensive)\b/.test(q);

  // 1. Travel / Trip / Goal / Affordability / Planning
  if (/\b(trip|europe|travel|vacation|holiday|plan|afford|buy|car|bike|iphone|laptop|goal|sav(e|ing) for)\b/.test(q) && !q.includes("recurring")) {
    const isEurope = q.includes("europe");
    const daysMatch = /(\d+)\s*day/.exec(q);
    const days = daysMatch ? Number(daysMatch[1]) : 7;
    const estCost = isEurope ? days * 22000 + 55000 : days * 12000 + 25000;
    const monthlySave = Math.max(1000, net);
    const monthsNeeded = (estCost / monthlySave).toFixed(1);
    const adjustedSurplus = net + flaggedTotal;
    const monthsIfRecovered = (estCost / Math.max(1000, adjustedSurplus)).toFixed(1);
    const destination = isEurope ? `Europe (${days} days)` : `${days}-day trip / goal`;

    return {
      reply:
        `### ${destination} · Financial Feasibility Brief\n\n` +
        `| Metric | Value |\n| :--- | ---: |\n` +
        `| Estimated Trip Budget | **₹${estCost.toLocaleString("en-IN")}** |\n` +
        `| Monthly Net Surplus | **₹${net.toLocaleString("en-IN")}** (${savingsPct}% savings rate) |\n` +
        `| Timeline at Current Pace | **${monthsNeeded} months** |\n` +
        (flaggedTotal > 0 ? `| Fast-Track (Post-Dispute) | **${monthsIfRecovered} months** |\n` : "") +
        `\n**Action Plan:**\n` +
        (isEurope
          ? `- **Cost Split:** Flights ₹58,000 · Stays ₹63,000 · Rail/Food/Passes ₹54,000 · Visa & Insurance ₹14,000 · Buffer ₹${(estCost - 189000).toLocaleString("en-IN")}\n`
          : "") +
        (flaggedTotal > 0
          ? `- **Priority Recovery:** Dispute the **₹${flaggedTotal.toLocaleString("en-IN")}** flagged card probe and trim Shopping (**₹${(byCat.get("Shopping")?.total ?? 0).toLocaleString("en-IN")}**).\n`
          : "") +
        `- **Execution:** Park **₹45,000/mo** in a liquid fund and lock flights 6 weeks out.`,
      tool_trace: [
        {
          tool: "run_sql_query",
          ok: true,
          detail:
            "SELECT transaction_type, SUM(amount) AS total_inr, COUNT(*) AS txns FROM agent_transactions GROUP BY transaction_type",
          row_count: 2,
          error: null,
          preview: {
            columns: ["transaction_type", "total_inr", "txns"],
            rows: [
              ["income", totalIn, incomes.length],
              ["expense", totalOut, expenses.length],
            ],
          },
        },
      ],
    };
  }

  // 2. Account Balance / Net Worth
  if (/\b(balance|net worth|how much money|left|cash in hand|available|overall situation)\b/.test(q)) {
    const activeNames = conns.filter((c) => c.status === "ACTIVE").map((c) => c.fip_name).join(", ");
    return {
      reply:
        `### Live Account & Liquidity Snapshot\n\n` +
        `| Metric | Amount | Details |\n| :--- | ---: | :--- |\n` +
        `| **Net Balance** | **₹${net.toLocaleString("en-IN")}** | ${conns.length} accounts (${activeNames || "Linked"}) |\n` +
        `| Total Inflow | ₹${totalIn.toLocaleString("en-IN")} | ${incomes.length} credit(s) |\n` +
        `| Total Outflow | ₹${totalOut.toLocaleString("en-IN")} | ${savingsPct}% savings rate |\n` +
        (flaggedTotal > 0
          ? `| **Pending Dispute** | **₹${flaggedTotal.toLocaleString("en-IN")}** | ${flagged.length} critical alert (effective balance: ₹${(net + flaggedTotal).toLocaleString("en-IN")}) |\n`
          : `| Security Status | Clear | 0 critical alerts |\n`),
      tool_trace: [
        {
          tool: "run_sql_query",
          ok: true,
          detail:
            "SELECT SUM(CASE WHEN transaction_type='income' THEN amount ELSE -amount END) AS net_balance, SUM(CASE WHEN transaction_type='income' THEN amount ELSE 0 END) AS inflow, SUM(CASE WHEN transaction_type='expense' THEN amount ELSE 0 END) AS outflow FROM agent_transactions",
          row_count: 1,
          error: null,
          preview: {
            columns: ["net_balance", "inflow", "outflow"],
            rows: [[net, totalIn, totalOut]],
          },
        },
      ],
    };
  }

  // 3. Fraud / Risk / Flagged
  if (/\b(fraud|risk|flag|suspicious|alert|probe|security)\b/.test(q)) {
    const sorted = [...txs].filter((t) => t.is_flagged || t.fraud_score >= 30).sort((a, b) => b.fraud_score - a.fraud_score);
    const top = flagged[0];
    return {
      reply: top
        ? `I found **${flagged.length} flagged alert(s)** (**₹${flaggedTotal.toLocaleString("en-IN")}**) and **${sorted.length - flagged.length} medium-risk item(s)**:\n` +
          sorted
            .map((f) => `• **${f.description}** — **₹${f.amount.toLocaleString("en-IN")}** (**${f.fraud_score.toFixed(1)}% ${f.risk_level}**)`)
            .join("\n")
        : "Your ledger currently has **0 flagged transactions** — all synced activity looks healthy.",
      tool_trace: [
        {
          tool: "run_sql_query",
          ok: true,
          detail:
            "SELECT description, merchant, amount, fraud_score, risk_level FROM agent_transactions WHERE is_flagged = TRUE OR fraud_score >= 30 ORDER BY fraud_score DESC LIMIT 10",
          row_count: sorted.length,
          error: null,
          preview: {
            columns: ["description", "merchant", "amount", "fraud_score", "risk_level"],
            rows: sorted.map((f) => [f.description, f.merchant ?? "-", f.amount, f.fraud_score, f.risk_level]),
          },
        },
      ],
    };
  }

  // 4. Recurring / Subscriptions
  if (/\b(recurring|subscription|bill|rent|fixed)\b/.test(q)) {
    const recurringKeywords = ["rent", "airtel", "bescom", "netflix", "cult.fit", "metro"];
    const matches = expenses
      .filter((t) => recurringKeywords.some((k) => `${t.description} ${t.merchant ?? ""}`.toLowerCase().includes(k)))
      .sort((a, b) => b.amount - a.amount);
    const totalRec = matches.reduce((s, t) => s + t.amount, 0);
    return {
      reply:
        `You have **${matches.length} recurring monthly commitments** totaling **₹${totalRec.toLocaleString("en-IN")}**:\n` +
        matches.map((m) => `• **${m.description}** — **₹${m.amount.toLocaleString("en-IN")}**`).join("\n"),
      tool_trace: [
        {
          tool: "run_sql_query",
          ok: true,
          detail:
            "SELECT description, category, amount FROM agent_transactions WHERE category IN ('Bills', 'Entertainment', 'Health') OR description ILIKE '%rent%' ORDER BY amount DESC LIMIT 10",
          row_count: matches.length,
          error: null,
          preview: {
            columns: ["description", "category", "amount"],
            rows: matches.map((m) => [m.description, m.category, m.amount]),
          },
        },
      ],
    };
  }

  // 5. Budget / Save / Cut spending
  if (/\b(budget|save|cut|overspen|limit)\b/.test(q)) {
    const over = budgets.filter((b) => b.over_budget);
    const topOver = over[0];
    return {
      reply: topOver
        ? `Your **${topOver.category}** budget is **${topOver.percent_used.toFixed(0)}% used** (**₹${topOver.spent_amount.toLocaleString("en-IN")}** vs **₹${topOver.limit_amount.toLocaleString("en-IN")}** limit) due to the flagged ₹19,499 card probe and ₹11,499 Flipkart headphones. Meanwhile **Food** (**53.7%**) and **Entertainment** (**58.0%**) are well within limits.`
        : `All **${budgets.length} budgets** are within limits, with a **${savingsPct}%** savings rate (**₹${net.toLocaleString("en-IN")}** net surplus).`,
      tool_trace: [
        {
          tool: "run_sql_query",
          ok: true,
          detail:
            "SELECT category, limit_amount, spent_amount, ROUND((spent_amount / limit_amount) * 100, 1) AS pct_used FROM agent_budgets ORDER BY pct_used DESC",
          row_count: budgets.length,
          error: null,
          preview: {
            columns: ["category", "limit_amount", "spent_amount", "pct_used"],
            rows: budgets.map((b) => [b.category, b.limit_amount, b.spent_amount, b.percent_used]),
          },
        },
      ],
    };
  }

  // 6. Specific Category Match (or inferred from recent chat history for follow-ups like "tell all 4")
  const matchedCat =
    catRows.find((c) => q.includes(c.cat.toLowerCase())) ??
    (wantsList ? catRows.find((c) => prevContext.includes(c.cat.toLowerCase())) : undefined);

  if (matchedCat) {
    const catTxs = expenses.filter((t) => t.category === matchedCat.cat).sort((a, b) => b.amount - a.amount);
    const topTx = catTxs[0];
    const pct = ((matchedCat.total / Math.max(1, totalOut)) * 100).toFixed(1);

    let replyText = "";
    if (wantsList) {
      replyText =
        `Here are all **${catTxs.length} ${matchedCat.cat} transactions** (total **₹${matchedCat.total.toLocaleString("en-IN")}**):\n` +
        catTxs
          .map(
            (t, idx) =>
              `${idx + 1}. **${t.description}** — **₹${t.amount.toLocaleString("en-IN")}** (${new Date(t.occurred_at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })})`
          )
          .join("\n");
    } else if (wantsMost && topTx) {
      replyText =
        `Your highest ${matchedCat.cat} spend was **${topTx.description}** at **₹${topTx.amount.toLocaleString("en-IN")}**.\n` +
        `Across all **${catTxs.length} ${matchedCat.cat} transactions**, you spent **₹${matchedCat.total.toLocaleString("en-IN")}** (${pct}% of outflow).`;
    } else {
      replyText =
        `You spent **₹${matchedCat.total.toLocaleString("en-IN")}** across **${catTxs.length} ${matchedCat.cat} transaction(s)** (${pct}% of total outflow).\n` +
        `• **Highest:** **${topTx?.description}** (**₹${topTx?.amount.toLocaleString("en-IN")}**)`;
    }

    return {
      reply: replyText,
      tool_trace: [
        {
          tool: "run_sql_query",
          ok: true,
          detail: `SELECT description, merchant, amount, occurred_at FROM agent_transactions WHERE category = '${matchedCat.cat}' AND transaction_type = 'expense' ORDER BY amount DESC`,
          row_count: catTxs.length,
          error: null,
          preview: {
            columns: ["description", "merchant", "amount"],
            rows: catTxs.map((t) => [t.description, t.merchant ?? "-", t.amount]),
          },
        },
      ],
    };
  }

  // 7. Specific Merchant Match
  const merchantMatch = txs
    .filter(
      (t) =>
        t.merchant &&
        q.split(/\s+/).some((w) => w.length >= 3 && `${t.merchant} ${t.description}`.toLowerCase().includes(w))
    )
    .sort((a, b) => b.amount - a.amount);

  if (merchantMatch.length > 0 && !/\b(cash|flow|spend|all|summary|overall)\b/.test(q)) {
    const sum = merchantMatch.reduce((s, t) => s + t.amount, 0);
    return {
      reply:
        `Found **${merchantMatch.length} matching record(s)** totaling **₹${sum.toLocaleString("en-IN")}**:\n` +
        merchantMatch.map((m) => `• **${m.description}** — **₹${m.amount.toLocaleString("en-IN")}**`).join("\n"),
      tool_trace: [
        {
          tool: "semantic_search_transactions",
          ok: true,
          detail: question,
          row_count: merchantMatch.length,
          error: null,
          preview: {
            columns: ["description", "category", "amount"],
            rows: merchantMatch.map((m) => [m.description, m.category, m.amount]),
          },
        },
      ],
    };
  }

  // 8. Highest / Most Overall Spend
  if (wantsMost) {
    const topExpense = [...expenses].sort((a, b) => b.amount - a.amount)[0];
    const topCat = catRows[0];
    return {
      reply:
        `Your largest single expense is **${topExpense?.description}** (**₹${(topExpense?.amount ?? 0).toLocaleString("en-IN")}**), and your top spending category is **${topCat?.cat}** (**₹${(topCat?.total ?? 0).toLocaleString("en-IN")}** across ${topCat?.count ?? 0} txns).`,
      tool_trace: [
        {
          tool: "run_sql_query",
          ok: true,
          detail: "SELECT description, category, amount FROM agent_transactions WHERE transaction_type = 'expense' ORDER BY amount DESC LIMIT 5",
          row_count: Math.min(5, expenses.length),
          error: null,
          preview: {
            columns: ["description", "category", "amount"],
            rows: [...expenses].sort((a, b) => b.amount - a.amount).slice(0, 5).map((e) => [e.description, e.category, e.amount]),
          },
        },
      ],
    };
  }

  // 9. Default: Complete Financial & Cashflow Overview
  const topCat = catRows[0];
  return {
    reply:
      `Here is your live snapshot across **${txs.length} transactions** and **${conns.length} linked bank accounts**:\n` +
      `• **Income:** **₹${totalIn.toLocaleString("en-IN")}**\n` +
      `• **Expenses:** **₹${totalOut.toLocaleString("en-IN")}**\n` +
      `• **Net Balance / Surplus:** **₹${net.toLocaleString("en-IN")}** (**${savingsPct}%** savings rate)\n` +
      `• **Top Category:** **${topCat?.cat ?? "N/A"}** (**₹${(topCat?.total ?? 0).toLocaleString("en-IN")}**)` +
      (flagged.length ? `\n• **Security:** **${flagged.length} critical alert** needs review.` : ""),
    tool_trace: [
      {
        tool: "run_sql_query",
        ok: true,
        detail:
          "SELECT category, COUNT(*) AS txns, SUM(amount) AS total_inr FROM agent_transactions WHERE transaction_type = 'expense' GROUP BY category ORDER BY total_inr DESC LIMIT 10",
        row_count: catRows.length,
        error: null,
        preview: {
          columns: ["category", "txns", "total_inr"],
          rows: catRows.map((c) => [c.cat, c.count, c.total]),
        },
      },
    ],
  };
}

class DemoStore {
  transactions: Transaction[] = initialTransactions();
  budgets: Budget[] = initialBudgets();
  connections: BankConnection[] = initialConnections();
  pipelineRuns: PipelineRun[] = [
    {
      pipeline_run_id: "run-demo-001",
      batch_id: "batch_2026_12_25_01",
      pipeline_name: "FinMind_Medallion_ETL",
      execution_status: "COMPLETED",
      start_time: dayAgo(0, 6, 0),
      end_time: dayAgo(0, 6, 1),
      records_extracted: 1240,
      records_processed: 1240,
      records_rejected: 8,
      records_written: 1232,
      execution_duration: 14.2,
      error_message: null,
      execution_environment: "local_spark",
      source_watermark: dayAgo(1, 0, 0),
      target_watermark: dayAgo(0, 6, 0),
      quality_score: 99.35,
    },
  ];
}

let store = new DemoStore();

export function resetDemoStore(): void {
  store = new DemoStore();
}

export function handleGuestRequest<T>(path: string, opts: { method?: string; json?: unknown } = {}): T {
  const method = (opts.method ?? "GET").toUpperCase();

  if (path.startsWith("/health")) {
    return { status: "ok", version: "3.0.0-demo" } as T;
  }

  if (path.startsWith("/transactions/me")) {
    const m = /offset=(\d+)/.exec(path);
    const offset = m ? Number(m[1]) : 0;
    return (offset === 0 ? [...store.transactions] : []) as T;
  }

  if (path === "/transaction/preview" && method === "POST") {
    const body = opts.json as { amount: number; category: Category; transaction_type: "income" | "expense"; description?: string };
    return scorePreview(body.amount, body.category, body.transaction_type, body.description ?? "") as T;
  }

  if (path === "/transaction/add" && method === "POST") {
    const body = opts.json as NewTransaction;
    const prev = scorePreview(body.amount, body.category, body.transaction_type, `${body.description} ${body.merchant ?? ""}`);
    const newTx: Transaction = {
      id: `demo-tx-${Date.now()}`,
      description: body.description,
      merchant: body.merchant ?? null,
      amount: body.amount,
      category: body.category,
      transaction_type: body.transaction_type,
      occurred_at: new Date().toISOString(),
      fraud_score: prev.fraud_score,
      risk_level: prev.risk_level,
      is_flagged: prev.is_flagged,
      fraud_factors: prev.risk_factors,
      is_anomaly: false,
      source: "manual",
    };
    store.transactions = [newTx, ...store.transactions];
    if (body.transaction_type === "expense") {
      store.budgets = store.budgets.map((b) =>
        b.category === body.category
          ? {
              ...b,
              spent_amount: b.spent_amount + body.amount,
              percent_used: Number((((b.spent_amount + body.amount) / b.limit_amount) * 100).toFixed(1)),
              over_budget: b.spent_amount + body.amount > b.limit_amount,
            }
          : b
      );
    }
    const res: AddTransactionResult = {
      id: newTx.id,
      fraud_score: newTx.fraud_score,
      risk_level: newTx.risk_level,
      is_flagged: newTx.is_flagged,
      risk_factors: prev.risk_factors,
      model_version: "lightgbm-demo-v3",
      degraded: false,
    };
    return res as T;
  }

  if (path.startsWith("/transaction/") && method === "DELETE") {
    const id = path.replace("/transaction/", "");
    store.transactions = store.transactions.filter((t) => t.id !== id);
    return undefined as T;
  }

  if (path === "/budgets/me") {
    return [...store.budgets] as T;
  }

  if (path === "/budget/set" && method === "POST") {
    const body = opts.json as { category: Category; limit_amount: number };
    const spent = store.transactions
      .filter((t) => t.transaction_type === "expense" && t.category === body.category)
      .reduce((s, t) => s + t.amount, 0);
    const existing = store.budgets.find((b) => b.category === body.category);
    if (existing) {
      store.budgets = store.budgets.map((b) =>
        b.category === body.category
          ? {
              ...b,
              limit_amount: body.limit_amount,
              spent_amount: spent,
              percent_used: Number(((spent / body.limit_amount) * 100).toFixed(1)),
              over_budget: spent > body.limit_amount,
            }
          : b
      );
    } else {
      store.budgets = [
        ...store.budgets,
        {
          category: body.category,
          month: currentMonth(),
          limit_amount: body.limit_amount,
          spent_amount: spent,
          percent_used: Number(((spent / body.limit_amount) * 100).toFixed(1)),
          over_budget: spent > body.limit_amount,
        },
      ];
    }
    return undefined as T;
  }

  if (path === "/anomalies/me") {
    const report: AnomalyReport = {
      status: "ok",
      method: "isolation_forest",
      scored_at: dayAgo(0, 3, 0),
      expense_count: store.transactions.filter((t) => t.transaction_type === "expense").length,
      min_required: 5,
      message: null,
      anomalies: [
        {
          id: "demo-tx-2",
          description: "Unknown Overseas POS · Card Probe",
          amount: 19499,
          category: "Shopping",
          occurred_at: dayAgo(1, 2, 14),
          anomaly_score: 0.91,
          method: "isolation_forest",
          reason: "2:14 AM international transaction 5.9× above baseline",
        },
      ],
    };
    return report as T;
  }

  if (path === "/forecast/me") {
    const base = new Date();
    const wk = (offsetWeeks: number) => {
      const d = new Date(base.getTime() + offsetWeeks * 7 * 86_400_000);
      return d.toISOString().slice(0, 10);
    };
    const resp: ForecastResponse = {
      status: "ok",
      model: "AutoARIMA · Conformal Bands",
      interval_method: "conformal",
      history_weeks: 16,
      total_next_4_weeks: 68500,
      computed_at: dayAgo(0, 4, 0),
      weekly: [
        { week_start: wk(1), mean: 16400, lo80: 14200, hi80: 18600, lo95: 13100, hi95: 19800 },
        { week_start: wk(2), mean: 17200, lo80: 14900, hi80: 19500, lo95: 13600, hi95: 20900 },
        { week_start: wk(3), mean: 16900, lo80: 14500, hi80: 19300, lo95: 13200, hi95: 20600 },
        { week_start: wk(4), mean: 18000, lo80: 15400, hi80: 20600, lo95: 14000, hi95: 22100 },
      ],
    };
    return resp as T;
  }

  if (path === "/analytics/refresh" && method === "POST") {
    return { status: "queued" } as T;
  }

  if (path === "/api/bank/connections") {
    return [...store.connections] as T;
  }

  if (path === "/api/bank/connect" && method === "POST") {
    const newConn: BankConnection = {
      id: `demo-conn-${Date.now()}`,
      fip_name: "Axis Bank · Demo AA",
      status: "ACTIVE",
      last_synced_at: new Date().toISOString(),
      consent_expiry: new Date(Date.now() + 180 * 86_400_000).toISOString(),
    };
    store.connections = [newConn, ...store.connections];
    return { consent_id: newConn.id, redirect_url: "", status: "ACTIVE" } as T;
  }

  if (path.startsWith("/api/bank/sync/") && method === "POST") {
    const id = path.replace("/api/bank/sync/", "");
    store.connections = store.connections.map((c) =>
      c.id === id ? { ...c, last_synced_at: new Date().toISOString(), status: "ACTIVE" } : c
    );
    return { status: "sync_queued" } as T;
  }

  if (path.startsWith("/api/bank/connections/") && method === "DELETE") {
    const id = path.replace("/api/bank/connections/", "");
    store.connections = store.connections.filter((c) => c.id !== id);
    return undefined as T;
  }

  if (path === "/chat" && method === "POST") {
    const body = opts.json as { message: string; chat_history?: { role: string; content: string }[] };
    return answerDemoChat(body.message, body.chat_history ?? [], store.transactions, store.budgets, store.connections) as T;
  }

  // Data Engineering demo endpoints
  if (path === "/api/data-engineering/overview") {
    const latest = store.pipelineRuns[0] ?? null;
    const overview: DEOverview = {
      has_runs: true,
      last_successful_run: latest,
      latest_run: latest,
      total_runs: store.pipelineRuns.length,
      failed_batches: 0,
      total_records_processed: store.pipelineRuns.reduce((s, r) => s + r.records_processed, 0),
      total_valid_records: store.pipelineRuns.reduce((s, r) => s + r.records_written, 0),
      total_rejected_records: store.pipelineRuns.reduce((s, r) => s + r.records_rejected, 0),
      latest_quality_score: latest?.quality_score ?? 99.35,
    };
    return overview as T;
  }

  if (path.startsWith("/api/data-engineering/pipeline-runs")) {
    return [...store.pipelineRuns] as T;
  }

  if (path.startsWith("/api/data-engineering/data-quality")) {
    const dq: DataQualityReport = {
      batch_id: store.pipelineRuns[0]?.batch_id ?? "batch_2026_12_25_01",
      pipeline_status: "COMPLETED",
      generated_at: dayAgo(0, 6, 1),
      processing_duration_seconds: 14.2,
      total_records: 1240,
      valid_records: 1232,
      rejected_records: 8,
      duplicate_records: 3,
      missing_value_counts: { merchant: 5 },
      rule_failure_counts: { negative_amount: 0, invalid_category: 3, null_merchant: 5 },
      quality_score: 99.35,
      quality_score_formula: "(valid_records / total_records) * 100",
    };
    return dq as T;
  }

  if (path.startsWith("/api/data-engineering/transactions/daily")) {
    const daily: DailyTransactionMetric[] = Array.from({ length: 14 }).map((_, idx) => ({
      full_date: dayAgo(13 - idx).slice(0, 10),
      transaction_count: 80 + ((idx * 17) % 45),
      total_expense: 18500 + ((idx * 4200) % 16000),
      total_income: idx % 7 === 0 ? 75000 : 12000,
      total_refunds: 450,
      flagged_count: idx === 12 ? 2 : idx % 5 === 0 ? 1 : 0,
      avg_fraud_score: idx === 12 ? 28.4 : 6.2,
    }));
    return daily as T;
  }

  if (path.startsWith("/api/data-engineering/transactions/monthly")) {
    const monthly: MonthlyTransactionMetric[] = [
      { year_month: "2026-09", transaction_count: 980, active_users: 42, total_expense: 342000, total_income: 510000, flagged_count: 4, avg_fraud_score: 5.8 },
      { year_month: "2026-10", transaction_count: 1120, active_users: 48, total_expense: 389000, total_income: 545000, flagged_count: 6, avg_fraud_score: 6.4 },
      { year_month: "2026-11", transaction_count: 1205, active_users: 53, total_expense: 368000, total_income: 590000, flagged_count: 3, avg_fraud_score: 4.9 },
      { year_month: "2026-12", transaction_count: 1240, active_users: 56, total_expense: 412000, total_income: 615000, flagged_count: 5, avg_fraud_score: 7.1 },
    ];
    return monthly as T;
  }

  if (path === "/api/data-engineering/category-spending") {
    const cats: CategorySpendingMetric[] = [
      { category_name: "Bills", transaction_count: 150, net_amount: 148000, avg_amount: 987, flagged_count: 0, share_pct: 36.0 },
      { category_name: "Shopping", transaction_count: 210, net_amount: 112000, avg_amount: 533, flagged_count: 3, share_pct: 27.2 },
      { category_name: "Food", transaction_count: 420, net_amount: 76000, avg_amount: 181, flagged_count: 0, share_pct: 18.4 },
      { category_name: "Transport", transaction_count: 290, net_amount: 44000, avg_amount: 152, flagged_count: 1, share_pct: 10.7 },
      { category_name: "Health", transaction_count: 85, net_amount: 32000, avg_amount: 376, flagged_count: 0, share_pct: 7.7 },
    ];
    return cats as T;
  }

  if (path.startsWith("/api/data-engineering/fraud-trends")) {
    const trends: FraudTrendMetric[] = [
      { full_date: dayAgo(4).slice(0, 10), risk_level: "LOW", transaction_count: 92, flagged_count: 0, flagged_amount: 0, avg_fraud_score: 4.1 },
      { full_date: dayAgo(3).slice(0, 10), risk_level: "MEDIUM", transaction_count: 14, flagged_count: 1, flagged_amount: 11499, avg_fraud_score: 44.2 },
      { full_date: dayAgo(1).slice(0, 10), risk_level: "CRITICAL", transaction_count: 3, flagged_count: 2, flagged_amount: 19499, avg_fraud_score: 91.8 },
    ];
    return trends as T;
  }

  if (path === "/api/data-engineering/warehouse-summary") {
    const ws: WarehouseSummary = {
      backend: "PostgreSQL Star Schema (Demo)",
      total_fact_rows: 4545,
      dim_users: 56,
      dim_dates: 365,
      dim_categories: 10,
      dim_merchants: 148,
    };
    return ws as T;
  }

  if (path === "/api/data-engineering/health") {
    const h: DEHealth = {
      status: "healthy",
      postgres_dw_ready: true,
      redis_ready: true,
      azure_configured: false,
    };
    return h as T;
  }

  if (path.startsWith("/api/data-engineering/pipeline/") && method === "POST") {
    const newRun: PipelineRun = {
      pipeline_run_id: `run-demo-${Date.now()}`,
      batch_id: `batch_${Date.now()}`,
      pipeline_name: "FinMind_Medallion_ETL",
      execution_status: "COMPLETED",
      start_time: new Date().toISOString(),
      end_time: new Date().toISOString(),
      records_extracted: 500,
      records_processed: 500,
      records_rejected: 2,
      records_written: 498,
      execution_duration: 3.4,
      error_message: null,
      execution_environment: "local_spark_demo",
      source_watermark: dayAgo(0, 0, 0),
      target_watermark: new Date().toISOString(),
      quality_score: 99.6,
    };
    store.pipelineRuns = [newRun, ...store.pipelineRuns];
    const resp: PipelineTriggerResponse = {
      status: "queued",
      pipeline_run_id: newRun.pipeline_run_id,
      batch_id: newRun.batch_id,
      message: "Demo batch completed in-memory.",
    };
    return resp as T;
  }

  return undefined as T;
}
