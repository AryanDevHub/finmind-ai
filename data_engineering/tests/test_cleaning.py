"""Tests for PySpark cleaning, category normalization, and deterministic deduplication."""
from __future__ import annotations

import pandas as pd
from pyspark.sql import SparkSession

from data_engineering.spark.bronze import pandas_to_bronze_df
from data_engineering.spark.cleaning import (
    deduplicate_transactions,
    handle_missing_values,
    normalize_categories,
    normalize_timestamps_to_utc,
    standardize_columns,
)


def test_cleaning_standardizes_aliases_and_deduplicates(spark: SparkSession) -> None:
    pdf = pd.DataFrame([
        {
            "id": "tx-1",
            "pseudonymous_user_id": "usr_1",
            "merchant": "Swiggy",
            "amount": 250.0,
            "currency": "inr",
            "category": "food & dining",
            "transaction_type": "EXPENSE",
            "occurred_at": "2026-11-01T10:00:00+05:30",
            "created_at": "2026-11-01T10:01:00+05:30",
            "fraud_score": 12.0,
            "risk_level": None,
            "is_flagged": None,
            "source": "bank_sync",
        },
        {
            "id": "tx-1",
            "pseudonymous_user_id": "usr_1",
            "merchant": "Swiggy",
            "amount": 250.0,
            "currency": "inr",
            "category": "food & dining",
            "transaction_type": "EXPENSE",
            "occurred_at": "2026-11-01T10:00:00+05:30",
            "created_at": "2026-11-01T10:02:00+05:30",
            "fraud_score": 15.0,
            "risk_level": None,
            "is_flagged": None,
            "source": "bank_sync",
        },
    ])
    bronze = pandas_to_bronze_df(spark, pdf, batch_id="b1", source_system="csv")
    cleaned = handle_missing_values(normalize_categories(normalize_timestamps_to_utc(standardize_columns(bronze))))
    deduped, dups = deduplicate_transactions(cleaned)

    assert deduped.count() == 1
    assert dups.count() == 1
    row = deduped.collect()[0]
    assert row["category"] == "Food"
    assert row["currency"] == "INR"
    assert row["transaction_type"] == "expense"
    assert row["risk_level"] == "LOW"
    assert row["fraud_score"] == 15.0  # Kept newer created_at
