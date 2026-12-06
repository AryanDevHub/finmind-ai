-- FinMind Analytical Data Warehouse — Fact Table (PostgreSQL `dw` schema)

CREATE TABLE IF NOT EXISTS dw.fact_transactions (
    transaction_key        BIGSERIAL PRIMARY KEY,
    source_transaction_id  VARCHAR(64) NOT NULL UNIQUE,
    user_key               BIGINT NOT NULL REFERENCES dw.dim_user(user_key),
    date_key               INTEGER NOT NULL REFERENCES dw.dim_date(date_key),
    category_key           BIGINT NOT NULL REFERENCES dw.dim_category(category_key),
    merchant_key           BIGINT NOT NULL REFERENCES dw.dim_merchant(merchant_key),
    transaction_amount     NUMERIC(14, 2) NOT NULL,
    transaction_type       VARCHAR(16) NOT NULL,
    currency               VARCHAR(8) NOT NULL DEFAULT 'INR',
    fraud_score            DOUBLE PRECISION NOT NULL,
    risk_level             VARCHAR(12) NOT NULL,
    is_flagged             BOOLEAN NOT NULL,
    source_system          VARCHAR(16) NOT NULL,
    batch_id               VARCHAR(64) NOT NULL,
    occurred_at_utc        TIMESTAMPTZ NOT NULL,
    loaded_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_dw_fact_date_key ON dw.fact_transactions (date_key);
CREATE INDEX IF NOT EXISTS ix_dw_fact_user_key ON dw.fact_transactions (user_key);
CREATE INDEX IF NOT EXISTS ix_dw_fact_category_key ON dw.fact_transactions (category_key);
CREATE INDEX IF NOT EXISTS ix_dw_fact_flagged ON dw.fact_transactions (is_flagged, date_key);
