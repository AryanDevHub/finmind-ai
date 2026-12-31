# FinMind AI — Analytical Data Warehouse (Phase 7)

> Last updated: **2026-12-31** · Loader: [`data_engineering/warehouse/loaders.py`](../data_engineering/warehouse/loaders.py)

## 1. Star Schema & Grain

- **Fact table grain:** One row per deduplicated transaction (`source_transaction_id` UNIQUE natural key).
- **Dimensions:** `dim_user` (pseudonymized SHA-256 + salt; raw PII excluded), `dim_date` (`YYYYMMDD` surrogate key), `dim_category`, `dim_merchant`.
- **Exact monetary storage (Phase 7D):** Added `amount_paise INTEGER NOT NULL DEFAULT 0` alongside backward-compatible `transaction_amount REAL`. Existing local SQLite DBs upgrade additively via `ALTER TABLE`.
- **Idempotency:** Upserts use `ON CONFLICT(source_transaction_id) DO UPDATE`, allowing safe replay of corrected records without creating duplicate facts.
- **Connection hygiene (Phase 7 fix):** `_connect()` uses an explicit context manager that closes the SQLite handle in `finally` (resolves Windows `WinError 32` handle leak).

## 2. Curated BI Queries

[`data_engineering/warehouse/queries/phase7_bi_queries.sql`](../data_engineering/warehouse/queries/phase7_bi_queries.sql) provides verified exact-paise queries for:
1. Monthly income & spending trend
2. Category contribution % (window sum over expense paise)
3. Top 15 merchants by exact expense paise & flagged volume
4. Risk tier distribution
5. Batch freshness & paise reconciliation summary

> All warehouse data locally uses synthetic generators — never claim commercial user adoption.
