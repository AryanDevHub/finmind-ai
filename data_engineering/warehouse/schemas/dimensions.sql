-- FinMind Analytical Data Warehouse — Dimension Tables (PostgreSQL `dw` schema)

CREATE SCHEMA IF NOT EXISTS dw;

CREATE TABLE IF NOT EXISTS dw.dim_user (
    user_key              BIGSERIAL PRIMARY KEY,
    pseudonymous_user_id  VARCHAR(64) NOT NULL UNIQUE,
    user_segment          VARCHAR(32) NOT NULL DEFAULT 'standard',
    first_seen_date       DATE NOT NULL,
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS dw.dim_date (
    date_key   INTEGER PRIMARY KEY,  -- YYYYMMDD
    full_date  DATE NOT NULL UNIQUE,
    day        SMALLINT NOT NULL,
    month      SMALLINT NOT NULL,
    quarter    SMALLINT NOT NULL,
    year       SMALLINT NOT NULL,
    weekday    VARCHAR(12) NOT NULL
);

CREATE TABLE IF NOT EXISTS dw.dim_category (
    category_key   BIGSERIAL PRIMARY KEY,
    category_name  VARCHAR(32) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dw.dim_merchant (
    merchant_key       BIGSERIAL PRIMARY KEY,
    merchant_name      VARCHAR(120) NOT NULL UNIQUE,
    merchant_category  VARCHAR(32)
);

CREATE INDEX IF NOT EXISTS ix_dw_dim_date_year_month ON dw.dim_date (year, month);
CREATE INDEX IF NOT EXISTS ix_dw_dim_merchant_cat ON dw.dim_merchant (merchant_category);
