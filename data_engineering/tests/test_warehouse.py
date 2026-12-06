"""Tests for Star Schema Data Warehouse integrity, surrogate keys, and SQL queries."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from data_engineering.warehouse.loaders import WarehouseLoader


def test_warehouse_star_schema_and_analytical_sql(tmp_path: Path) -> None:
    db_path = tmp_path / "test_dw.db"
    loader = WarehouseLoader(db_path)

    df = pd.DataFrame([
        {
            "transaction_id": "tx-w1",
            "pseudonymous_user_id": "usr_001",
            "merchant": "Amazon",
            "amount": 1200.0,
            "currency": "INR",
            "category": "Shopping",
            "transaction_type": "expense",
            "occurred_at_utc": "2026-11-20T10:00:00+00:00",
            "fraud_score": 88.5,
            "risk_level": "CRITICAL",
            "is_flagged": True,
            "source": "bank_sync",
            "batch_id": "b1",
        },
        {
            "transaction_id": "tx-w2",
            "pseudonymous_user_id": "usr_001",
            "merchant": "Swiggy",
            "amount": 350.0,
            "currency": "INR",
            "category": "Food",
            "transaction_type": "expense",
            "occurred_at_utc": "2026-11-20T12:00:00+00:00",
            "fraud_score": 4.0,
            "risk_level": "LOW",
            "is_flagged": False,
            "source": "manual",
            "batch_id": "b1",
        },
    ])

    summary = loader.load_from_pandas(df)
    assert summary.total_fact_rows == 2
    assert summary.dim_users == 1
    assert summary.dim_dates == 1
    assert summary.dim_categories == 2
    assert summary.dim_merchants == 2

    # Idempotent reload of the same DataFrame
    summary2 = loader.load_from_pandas(df)
    assert summary2.total_fact_rows == 2

    rows = loader.query("""
        SELECT c.category_name, SUM(f.is_flagged) AS flagged
        FROM fact_transactions f
        JOIN dim_category c ON f.category_key = c.category_key
        GROUP BY c.category_name
        ORDER BY flagged DESC
    """)
    assert rows[0]["category_name"] == "Shopping"
    assert rows[0]["flagged"] == 1
