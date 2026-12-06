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
    ) -> pd.DataFrame:
        """Extract transactions strictly after `(since_occurred_at, since_id)` in a READ ONLY transaction."""
        base_sql = """
            SELECT
                id::text AS id,
                user_id::text AS raw_user_id,
                merchant,
                amount::float8 AS amount,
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
                base_sql += """
                    WHERE (occurred_at > :since_ts)
                       OR (occurred_at = :since_ts AND id::text > :since_id)
                """
                params["since_id"] = since_id
            else:
                base_sql += " WHERE occurred_at > :since_ts"
            params["since_ts"] = since_occurred_at

        base_sql += " ORDER BY occurred_at ASC, id ASC LIMIT :limit"

        with self.engine.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            df = pd.read_sql_query(text(base_sql), conn, params=params)

        if df.empty:
            df["pseudonymous_user_id"] = pd.Series(dtype="object")
        else:
            df["pseudonymous_user_id"] = df["raw_user_id"].map(
                lambda uid: pseudonymize_user_id(uid, self.pseudonym_salt)
            )
        df = df.drop(columns=["raw_user_id"], errors="ignore")
        df["currency"] = "INR"
        return df

    def dispose(self) -> None:
        self.engine.dispose()
