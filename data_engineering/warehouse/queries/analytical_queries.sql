-- Curated analytical SQL queries for FinMind Data Warehouse

-- 1. Daily volume and fraud rate
SELECT
    d.full_date,
    COUNT(*) AS tx_count,
    ROUND(SUM(CASE WHEN f.transaction_type = 'expense' THEN f.transaction_amount ELSE 0 END), 2) AS total_expense,
    SUM(CASE WHEN f.is_flagged THEN 1 ELSE 0 END) AS flagged_count,
    ROUND(AVG(f.fraud_score), 2) AS avg_fraud_score
FROM fact_transactions f
JOIN dim_date d ON f.date_key = d.date_key
GROUP BY d.full_date
ORDER BY d.full_date DESC;

-- 2. Category spending summary
SELECT
    c.category_name,
    COUNT(*) AS tx_count,
    ROUND(SUM(f.transaction_amount), 2) AS net_amount,
    SUM(CASE WHEN f.is_flagged THEN 1 ELSE 0 END) AS flagged_count
FROM fact_transactions f
JOIN dim_category c ON f.category_key = c.category_key
GROUP BY c.category_name
ORDER BY tx_count DESC;

-- 3. Top merchants by flagged volume
SELECT
    m.merchant_name,
    COUNT(*) AS tx_count,
    SUM(CASE WHEN f.is_flagged THEN 1 ELSE 0 END) AS flagged_count,
    ROUND(AVG(f.fraud_score), 2) AS avg_fraud_score
FROM fact_transactions f
JOIN dim_merchant m ON f.merchant_key = m.merchant_key
GROUP BY m.merchant_name
HAVING SUM(CASE WHEN f.is_flagged THEN 1 ELSE 0 END) > 0
ORDER BY flagged_count DESC, avg_fraud_score DESC
LIMIT 20;
