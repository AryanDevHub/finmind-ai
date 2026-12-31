-- Phase 7 Curated BI & Operational Analytics Queries (Exact Minor-Unit Paise)
-- Compatible with SQLite Star Schema (local_lake/warehouse/finmind_dw.db)

-- 1. Monthly Spending & Income Trend (exact paise -> rupees)
SELECT
    d.year || '-' || printf('%02d', d.month) AS month,
    ROUND(SUM(CASE WHEN f.transaction_type = 'income' THEN f.amount_paise ELSE 0 END) / 100.0, 2) AS total_income_inr,
    ROUND(SUM(CASE WHEN f.transaction_type = 'expense' THEN f.amount_paise ELSE 0 END) / 100.0, 2) AS total_expense_inr,
    COUNT(*) AS tx_count
FROM fact_transactions f
JOIN dim_date d ON f.date_key = d.date_key
GROUP BY d.year, d.month
ORDER BY d.year DESC, d.month DESC;

-- 2. Category Contribution % (expense share with window sum)
WITH cat_totals AS (
    SELECT
        c.category_name,
        SUM(f.amount_paise) AS expense_paise,
        COUNT(*) AS tx_count
    FROM fact_transactions f
    JOIN dim_category c ON f.category_key = c.category_key
    WHERE f.transaction_type = 'expense'
    GROUP BY c.category_name
)
SELECT
    category_name,
    tx_count,
    ROUND(expense_paise / 100.0, 2) AS expense_inr,
    ROUND(100.0 * expense_paise / NULLIF(SUM(expense_paise) OVER (), 0), 2) AS pct_share
FROM cat_totals
ORDER BY expense_paise DESC;

-- 3. Merchant Concentration (Top 15 by exact expense paise)
SELECT
    m.merchant_name,
    COUNT(*) AS tx_count,
    ROUND(SUM(f.amount_paise) / 100.0, 2) AS total_inr,
    SUM(CASE WHEN f.is_flagged = 1 THEN 1 ELSE 0 END) AS flagged_count
FROM fact_transactions f
JOIN dim_merchant m ON f.merchant_key = m.merchant_key
GROUP BY m.merchant_name
ORDER BY SUM(f.amount_paise) DESC
LIMIT 15;

-- 4. Risk Tier Distribution
SELECT
    f.risk_level,
    COUNT(*) AS tx_count,
    ROUND(AVG(f.fraud_score), 2) AS avg_fraud_score,
    ROUND(SUM(f.amount_paise) / 100.0, 2) AS total_inr
FROM fact_transactions f
GROUP BY f.risk_level
ORDER BY tx_count DESC;

-- 5. Batch Freshness & Reconciliation Summary
SELECT
    f.batch_id,
    COUNT(*) AS fact_rows,
    SUM(f.amount_paise) AS total_paise,
    MIN(f.occurred_at_utc) AS min_occurred_utc,
    MAX(f.occurred_at_utc) AS max_occurred_utc
FROM fact_transactions f
GROUP BY f.batch_id
ORDER BY max_occurred_utc DESC;
