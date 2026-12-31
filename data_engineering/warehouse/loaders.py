"""Idempotent Star Schema Warehouse Loader (SQLite local default + PostgreSQL `dw`)."""
from __future__ import annotations

import contextlib
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


@dataclass
class WarehouseLoadResult:
    backend: str
    target: str
    facts_upserted: int
    total_fact_rows: int
    dim_users: int
    dim_dates: int
    dim_categories: int
    dim_merchants: int


SQLITE_DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS dim_user (
    user_key INTEGER PRIMARY KEY AUTOINCREMENT,
    pseudonymous_user_id TEXT NOT NULL UNIQUE,
    user_segment TEXT NOT NULL DEFAULT 'standard',
    first_seen_date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_key INTEGER PRIMARY KEY,
    full_date TEXT NOT NULL UNIQUE,
    day INTEGER NOT NULL,
    month INTEGER NOT NULL,
    quarter INTEGER NOT NULL,
    year INTEGER NOT NULL,
    weekday TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_category (
    category_key INTEGER PRIMARY KEY AUTOINCREMENT,
    category_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_merchant (
    merchant_key INTEGER PRIMARY KEY AUTOINCREMENT,
    merchant_name TEXT NOT NULL UNIQUE,
    merchant_category TEXT
);

CREATE TABLE IF NOT EXISTS fact_transactions (
    transaction_key INTEGER PRIMARY KEY AUTOINCREMENT,
    source_transaction_id TEXT NOT NULL UNIQUE,
    user_key INTEGER NOT NULL REFERENCES dim_user(user_key),
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
    category_key INTEGER NOT NULL REFERENCES dim_category(category_key),
    merchant_key INTEGER NOT NULL REFERENCES dim_merchant(merchant_key),
    transaction_amount REAL NOT NULL,
    amount_paise INTEGER NOT NULL DEFAULT 0,
    transaction_type TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'INR',
    fraud_score REAL NOT NULL,
    risk_level TEXT NOT NULL,
    is_flagged INTEGER NOT NULL,
    source_system TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    occurred_at_utc TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_fact_date_key ON fact_transactions(date_key);
CREATE INDEX IF NOT EXISTS ix_fact_user_key ON fact_transactions(user_key);
CREATE INDEX IF NOT EXISTS ix_fact_category_key ON fact_transactions(category_key);
CREATE INDEX IF NOT EXISTS ix_fact_flagged ON fact_transactions(is_flagged, date_key);
"""


class WarehouseLoader:
    """Loads Silver financial records into the Star Schema (SQLite locally or Postgres `dw`)."""

    def __init__(self, sqlite_path: str | Path) -> None:
        self.sqlite_path = Path(sqlite_path)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.sqlite_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            with conn:
                yield conn
        finally:
            conn.close()

    def ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SQLITE_DDL)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(fact_transactions)").fetchall()}
            if "amount_paise" not in cols:
                conn.execute("ALTER TABLE fact_transactions ADD COLUMN amount_paise INTEGER NOT NULL DEFAULT 0")
                conn.commit()

    def total_amount_paise(self, *, batch_id: str | None = None) -> int:
        self.ensure_schema()
        with self._connect() as conn:
            if batch_id:
                row = conn.execute("SELECT COALESCE(SUM(amount_paise), 0) FROM fact_transactions WHERE batch_id = ?", (batch_id,)).fetchone()
            else:
                row = conn.execute("SELECT COALESCE(SUM(amount_paise), 0) FROM fact_transactions").fetchone()
            return int(row[0] or 0)

    def load_from_pandas(self, df: pd.DataFrame) -> WarehouseLoadResult:
        """Idempotently load dimensions and facts from a Silver pandas DataFrame."""
        self.ensure_schema()
        if df.empty:
            return self.get_summary()

        work = df.copy()
        work["merchant_clean"] = work["merchant"].fillna("UNKNOWN_MERCHANT").astype(str)
        work["currency_clean"] = work["currency"].fillna("INR").astype(str)
        occ_dt = pd.to_datetime(work["occurred_at_utc"], utc=True)
        work["full_date"] = occ_dt.dt.strftime("%Y-%m-%d")
        work["date_key"] = occ_dt.dt.strftime("%Y%m%d").astype(int)

        with self._connect() as conn:
            # 1. Dim User (late-arriving safe)
            user_rows = (
                work.groupby("pseudonymous_user_id", as_index=False)["full_date"]
                .min()
                .itertuples(index=False, name=None)
            )
            conn.executemany(
                "INSERT OR IGNORE INTO dim_user (pseudonymous_user_id, first_seen_date) VALUES (?, ?)",
                list(user_rows),
            )

            # 2. Dim Date
            unique_dates = occ_dt.dt.normalize().drop_duplicates()
            date_rows = [
                (
                    int(d.strftime("%Y%m%d")),
                    d.strftime("%Y-%m-%d"),
                    int(d.day),
                    int(d.month),
                    int((d.month - 1) // 3 + 1),
                    int(d.year),
                    d.strftime("%A"),
                )
                for d in unique_dates
            ]
            conn.executemany(
                "INSERT OR IGNORE INTO dim_date (date_key, full_date, day, month, quarter, year, weekday) VALUES (?, ?, ?, ?, ?, ?, ?)",
                date_rows,
            )

            # 3. Dim Category
            cat_rows = [(str(c),) for c in work["category"].dropna().unique()]
            conn.executemany("INSERT OR IGNORE INTO dim_category (category_name) VALUES (?)", cat_rows)

            # 4. Dim Merchant
            merch_rows = list(
                work[["merchant_clean", "category"]]
                .drop_duplicates(subset=["merchant_clean"])
                .itertuples(index=False, name=None)
            )
            conn.executemany(
                "INSERT OR IGNORE INTO dim_merchant (merchant_name, merchant_category) VALUES (?, ?)",
                merch_rows,
            )

            # Build surrogate key lookups
            user_map = dict(conn.execute("SELECT pseudonymous_user_id, user_key FROM dim_user").fetchall())
            cat_map = dict(conn.execute("SELECT category_name, category_key FROM dim_category").fetchall())
            merch_map = dict(conn.execute("SELECT merchant_name, merchant_key FROM dim_merchant").fetchall())

            # 5. Fact Transactions (upsert on source_transaction_id with exact minor-unit amount_paise)
            from data_engineering.quality.reconciliation import to_paise
            fact_rows: list[tuple[Any, ...]] = []
            for row in work.itertuples(index=False):
                paise_val = int(getattr(row, "amount_paise", to_paise(row.amount)))
                fact_rows.append((
                    str(row.transaction_id),
                    int(user_map[str(row.pseudonymous_user_id)]),
                    int(row.date_key),
                    int(cat_map[str(row.category)]),
                    int(merch_map[str(row.merchant_clean)]),
                    float(row.amount),
                    paise_val,
                    str(row.transaction_type),
                    str(row.currency_clean),
                    float(row.fraud_score),
                    str(row.risk_level),
                    1 if bool(row.is_flagged) else 0,
                    str(row.source),
                    str(row.batch_id),
                    str(row.occurred_at_utc),
                ))

            conn.executemany(
                """
                INSERT INTO fact_transactions (
                    source_transaction_id, user_key, date_key, category_key, merchant_key,
                    transaction_amount, amount_paise, transaction_type, currency, fraud_score, risk_level,
                    is_flagged, source_system, batch_id, occurred_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_transaction_id) DO UPDATE SET
                    transaction_amount = excluded.transaction_amount,
                    amount_paise = excluded.amount_paise,
                    fraud_score = excluded.fraud_score,
                    risk_level = excluded.risk_level,
                    is_flagged = excluded.is_flagged,
                    batch_id = excluded.batch_id
                """,
                fact_rows,
            )
            conn.commit()

        summary = self.get_summary()
        summary.facts_upserted = len(fact_rows)
        return summary

    def get_summary(self) -> WarehouseLoadResult:
        self.ensure_schema()
        with self._connect() as conn:
            total_facts = conn.execute("SELECT COUNT(*) FROM fact_transactions").fetchone()[0]
            dim_users = conn.execute("SELECT COUNT(*) FROM dim_user").fetchone()[0]
            dim_dates = conn.execute("SELECT COUNT(*) FROM dim_date").fetchone()[0]
            dim_cats = conn.execute("SELECT COUNT(*) FROM dim_category").fetchone()[0]
            dim_merchants = conn.execute("SELECT COUNT(*) FROM dim_merchant").fetchone()[0]
        return WarehouseLoadResult(
            backend="sqlite",
            target=str(self.sqlite_path),
            facts_upserted=0,
            total_fact_rows=int(total_facts),
            dim_users=int(dim_users),
            dim_dates=int(dim_dates),
            dim_categories=int(dim_cats),
            dim_merchants=int(dim_merchants),
        )

    def query(self, sql: str) -> list[dict[str, Any]]:
        self.ensure_schema()
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(sql).fetchall()
            return [dict(r) for r in rows]
