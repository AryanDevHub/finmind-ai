"""Tests for Data Quality validation rules and quarantine handling."""
from __future__ import annotations

import pandas as pd
from pyspark.sql import SparkSession

from data_engineering.quality.quality_engine import QualityEngine
from data_engineering.spark.bronze import pandas_to_bronze_df
from data_engineering.spark.silver import transform_to_silver_candidates


def test_quality_rules_allow_negative_refund_and_reject_invalid_rows(spark: SparkSession) -> None:
    pdf = pd.DataFrame([
        # Valid negative refund
        {"id": "tx-ok-refund", "pseudonymous_user_id": "usr_1", "merchant": "Amazon", "amount": -500.0, "currency": "INR", "category": "Shopping", "transaction_type": "refund", "occurred_at": "2026-11-01T10:00:00Z", "created_at": "2026-11-01T10:00:00Z", "fraud_score": 5.0, "risk_level": "LOW", "is_flagged": False, "source": "bank_sync"},
        # Invalid negative expense
        {"id": "tx-bad-exp", "pseudonymous_user_id": "usr_1", "merchant": "Amazon", "amount": -100.0, "currency": "INR", "category": "Shopping", "transaction_type": "expense", "occurred_at": "2026-11-01T10:00:00Z", "created_at": "2026-11-01T10:00:00Z", "fraud_score": 5.0, "risk_level": "LOW", "is_flagged": False, "source": "bank_sync"},
        # Invalid type + invalid fraud score + invalid currency
        {"id": "tx-bad-multi", "pseudonymous_user_id": "usr_1", "merchant": "X", "amount": 50.0, "currency": "ZZZ", "category": "Other", "transaction_type": "unknown_tx", "occurred_at": "2026-11-01T10:00:00Z", "created_at": "2026-11-01T10:00:00Z", "fraud_score": 150.0, "risk_level": "LOW", "is_flagged": False, "source": "manual"},
        # Missing transaction ID
        {"id": None, "pseudonymous_user_id": "usr_2", "merchant": "Uber", "amount": 120.0, "currency": "INR", "category": "Transport", "transaction_type": "expense", "occurred_at": "2026-11-01T10:00:00Z", "created_at": "2026-11-01T10:00:00Z", "fraud_score": 2.0, "risk_level": "LOW", "is_flagged": False, "source": "manual"},
    ])
    bronze = pandas_to_bronze_df(spark, pdf, batch_id="b-qual", source_system="csv")
    deduped, dup_count = transform_to_silver_candidates(bronze)
    res = QualityEngine().validate(deduped, duplicate_count=dup_count)

    assert res.valid_records == 1
    assert res.rejected_records == 3
    assert res.quality_score == 25.0
    assert res.rule_failure_counts["INVALID_AMOUNT"] == 1
    assert res.rule_failure_counts["INVALID_TRANSACTION_TYPE"] == 1
    assert res.rule_failure_counts["INVALID_FRAUD_SCORE"] == 1
    assert res.rule_failure_counts["INVALID_CURRENCY"] == 1
    assert res.rule_failure_counts["MISSING_TRANSACTION_ID"] == 1
