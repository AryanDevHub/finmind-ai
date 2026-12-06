"""Declarative PySpark validation rules for financial transactions."""
from __future__ import annotations

from dataclasses import dataclass

from pyspark.sql import Column
from pyspark.sql import functions as F

from data_engineering.spark.schema import (
    VALID_CATEGORIES,
    VALID_CURRENCIES,
    VALID_TRANSACTION_TYPES,
)


@dataclass(frozen=True)
class ValidationRule:
    code: str
    description: str
    failure_condition: Column


def get_transaction_validation_rules() -> list[ValidationRule]:
    """Return all financial data quality rules.

    Note: `refund`, `reversal`, and `adjustment` transactions are permitted to have
    negative amounts; `income` and `expense` must be strictly positive.
    """
    return [
        ValidationRule(
            code="MISSING_TRANSACTION_ID",
            description="transaction_id is null or empty",
            failure_condition=F.col("transaction_id").isNull() | (F.trim(F.col("transaction_id")) == ""),
        ),
        ValidationRule(
            code="MISSING_USER_ID",
            description="pseudonymous_user_id is null or empty",
            failure_condition=F.col("pseudonymous_user_id").isNull() | (F.trim(F.col("pseudonymous_user_id")) == ""),
        ),
        ValidationRule(
            code="INVALID_OCCURRED_AT",
            description="occurred_at_utc could not be parsed as a valid timestamp",
            failure_condition=F.col("occurred_at_utc").isNull(),
        ),
        ValidationRule(
            code="INVALID_TRANSACTION_TYPE",
            description="transaction_type not in allowed set",
            failure_condition=F.col("transaction_type").isNull() | ~F.col("transaction_type").isin(list(VALID_TRANSACTION_TYPES)),
        ),
        ValidationRule(
            code="INVALID_AMOUNT",
            description="amount is null/NaN/zero, or negative for income/expense",
            failure_condition=(
                F.col("amount").isNull()
                | F.isnan(F.col("amount"))
                | (F.col("amount") == 0.0)
                | (F.col("transaction_type").isin(["income", "expense"]) & (F.col("amount") <= 0.0))
            ),
        ),
        ValidationRule(
            code="INVALID_CATEGORY",
            description="category is null or not in canonical FinMind categories",
            failure_condition=F.col("category").isNull() | ~F.col("category").isin(list(VALID_CATEGORIES)),
        ),
        ValidationRule(
            code="INVALID_CURRENCY",
            description="currency is present but not in supported ISO codes",
            failure_condition=F.col("currency").isNotNull() & ~F.col("currency").isin(list(VALID_CURRENCIES)),
        ),
        ValidationRule(
            code="INVALID_FRAUD_SCORE",
            description="fraud_score is null, NaN, or outside [0, 100]",
            failure_condition=(
                F.col("fraud_score").isNull()
                | F.isnan(F.col("fraud_score"))
                | (F.col("fraud_score") < 0.0)
                | (F.col("fraud_score") > 100.0)
            ),
        ),
    ]
