"""PySpark schemas and financial domain constants for Bronze and Silver layers."""
from __future__ import annotations

from pyspark.sql.types import (
    BooleanType,
    DoubleType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

VALID_TRANSACTION_TYPES = frozenset({"income", "expense", "refund", "reversal", "adjustment"})
VALID_CATEGORIES = frozenset({
    "Food", "Transport", "Shopping", "Entertainment", "Bills",
    "Health", "Education", "Salary", "Investment", "Other",
})
VALID_CURRENCIES = frozenset({"INR", "USD", "EUR", "GBP", "SGD", "AED"})
VALID_RISK_LEVELS = frozenset({"LOW", "MEDIUM", "HIGH", "CRITICAL"})

CATEGORY_ALIASES: dict[str, str] = {
    "food": "Food",
    "food & dining": "Food",
    "dining": "Food",
    "groceries": "Food",
    "transport": "Transport",
    "travel": "Transport",
    "commute": "Transport",
    "shopping": "Shopping",
    "retail": "Shopping",
    "entertainment": "Entertainment",
    "bills": "Bills",
    "utilities": "Bills",
    "health": "Health",
    "healthcare": "Health",
    "medical": "Health",
    "education": "Education",
    "salary": "Salary",
    "payroll": "Salary",
    "investment": "Investment",
    "investments": "Investment",
    "other": "Other",
}

RAW_TRANSACTION_SCHEMA = StructType([
    StructField("id", StringType(), True),
    StructField("pseudonymous_user_id", StringType(), True),
    StructField("merchant", StringType(), True),
    StructField("amount", DoubleType(), True),
    StructField("currency", StringType(), True),
    StructField("category", StringType(), True),
    StructField("transaction_type", StringType(), True),
    StructField("occurred_at", StringType(), True),
    StructField("created_at", StringType(), True),
    StructField("fraud_score", DoubleType(), True),
    StructField("risk_level", StringType(), True),
    StructField("is_flagged", BooleanType(), True),
    StructField("source", StringType(), True),
])

SILVER_TRANSACTION_SCHEMA = StructType([
    StructField("transaction_id", StringType(), False),
    StructField("pseudonymous_user_id", StringType(), False),
    StructField("merchant", StringType(), True),
    StructField("amount", DoubleType(), False),
    StructField("currency", StringType(), True),
    StructField("category", StringType(), False),
    StructField("transaction_type", StringType(), False),
    StructField("occurred_at_utc", TimestampType(), False),
    StructField("created_at_utc", TimestampType(), True),
    StructField("occurred_date", StringType(), False),
    StructField("fraud_score", DoubleType(), False),
    StructField("risk_level", StringType(), False),
    StructField("is_flagged", BooleanType(), False),
    StructField("source", StringType(), False),
    StructField("batch_id", StringType(), False),
    StructField("ingestion_timestamp", TimestampType(), False),
])
