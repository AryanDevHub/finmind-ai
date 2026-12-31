"""Read-only PostgreSQL extractor for FinMind operational transactions.

Security & Governance:
- Uses a READ ONLY transaction (`SET TRANSACTION READ ONLY`) and prefers a dedicated
  read-only role (`DE_POSTGRES_RO_URL`).
- Excludes PII (`description`) from analytical extracts.
- Pseudonymizes `user_id` with SHA-256 + configurable salt.
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any

import pandas as pd
from sqlalchemy import create_engine, text


def pseudonymize_user_id(user_id: Any, salt: str) -> str:
    raw = f"{salt}:{user_id}".encode("utf-8")
    return "usr_" + hashlib.sha256(raw).hexdigest()[:24]


class PostgresExtractor:
    """Incremental read-only extractor against FinMind PostgreSQL `transactions`."""

    def __init__(self, dsn: str, pseudonym_salt: str = "finmind-de-local-salt") -> None:
        if not dsn:
            raise ValueError("PostgreSQL DSN is required for PostgresExtractor.")
        # Ensure sync psycopg2 driver for batch extraction
        sync_dsn = dsn.replace("postgresql+asyncpg://", "postgresql+psycopg2://")
        if sync_dsn.startswith("postgresql://"):
            sync_dsn = sync_dsn.replace("postgresql://", "postgresql+psycopg2://", 1)
        self.engine = create_engine(sync_dsn, pool_pre_ping=True)
        self.pseudonym_salt = pseudonym_salt

    def extract_incremental(
        self,
        since_occurred_at: datetime | None = None,
        since_id: str | None = None,
        limit: int = 50_000,
        *,
        use_arrival_time: bool = True,
    ) -> pd.DataFrame:
        """Extract transactions strictly after `(cursor_ts, since_id)` in a READ ONLY transaction.

        Uses `created_at` (arrival time) by default so late-arriving transactions whose
        event-time `occurred_at` precedes the previous watermark are not silently dropped.
        Extracts `amount::text` to avoid binary floating-point rounding drift.
        """
        cursor_col = "created_at" if use_arrival_time else "occurred_at"
        base_sql = """
            SELECT
                id::text AS id,
                user_id::text AS raw_user_id,
                merchant,
                amount::text AS amount_text,
                category,
                transaction_type,
                occurred_at,
                created_at,
                fraud_score,
                risk_level,
                is_flagged,
                source
            FROM transactions
        """
        params: dict[str, Any] = {"limit": limit}
        if since_occurred_at is not None:
            if since_id is not None:
                base_sql += f"""
                    WHERE ({cursor_col} > :since_ts)
                       OR ({cursor_col} = :since_ts AND id::text > :since_id)
                """
                params["since_id"] = since_id
            else:
                base_sql += f" WHERE {cursor_col} > :since_ts"
            params["since_ts"] = since_occurred_at

        base_sql += f" ORDER BY {cursor_col} ASC, id ASC LIMIT :limit"

        with self.engine.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            df = pd.read_sql_query(text(base_sql), conn, params=params)

        if df.empty:
            df["pseudonymous_user_id"] = pd.Series(dtype="object")
            df["amount"] = pd.Series(dtype="object")
            df["amount_paise"] = pd.Series(dtype="int64")
        else:
            from data_engineering.quality.reconciliation import to_paise
            df["pseudonymous_user_id"] = df["raw_user_id"].map(
                lambda uid: pseudonymize_user_id(uid, self.pseudonym_salt)
            )
            df["amount_paise"] = df["amount_text"].map(to_paise)
            df["amount"] = df["amount_text"]
        df = df.drop(columns=["raw_user_id", "amount_text"], errors="ignore")
        df["currency"] = "INR"
        return df

    def dispose(self) -> None:
        self.engine.dispose()
