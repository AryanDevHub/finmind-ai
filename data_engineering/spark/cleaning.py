"""Reusable PySpark cleaning, standardization, and deterministic deduplication."""
from __future__ import annotations

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from data_engineering.spark.schema import CATEGORY_ALIASES, VALID_CATEGORIES


def standardize_columns(df: DataFrame) -> DataFrame:
    """Rename raw columns to canonical Silver names and trim string fields."""
    out = df
    if "id" in out.columns and "transaction_id" not in out.columns:
        out = out.withColumnRenamed("id", "transaction_id")
    for col_name in ("transaction_id", "pseudonymous_user_id", "merchant", "currency", "category", "transaction_type", "risk_level", "source"):
        if col_name in out.columns:
            out = out.withColumn(col_name, F.trim(F.col(col_name)))
    return out


def normalize_timestamps_to_utc(df: DataFrame) -> DataFrame:
    """Parse ISO-8601 timestamps into UTC TimestampType and derive occurred_date."""
    return (
        df.withColumn("occurred_at_utc", F.to_timestamp(F.col("occurred_at")))
        .withColumn("created_at_utc", F.to_timestamp(F.col("created_at")))
        .withColumn("occurred_date", F.date_format(F.col("occurred_at_utc"), "yyyy-MM-dd"))
    )


def normalize_categories(df: DataFrame) -> DataFrame:
    """Map known category aliases to canonical FinMind categories; leave invalid/unknown intact for validation."""
    mapping_expr = F.create_map([F.lit(x) for kv in CATEGORY_ALIASES.items() for x in kv])
    lowered = F.lower(F.col("category"))
    mapped = mapping_expr[lowered]
    return df.withColumn(
        "category",
        F.when(F.col("category").isin(list(VALID_CATEGORIES)), F.col("category"))
        .when(mapped.isNotNull(), mapped)
        .otherwise(F.col("category")),
    )


def handle_missing_values(df: DataFrame) -> DataFrame:
    """Apply safe defaults without fabricating merchant or currency identifiers."""
    return (
        df.withColumn("source", F.coalesce(F.col("source"), F.lit("unknown")))
        .withColumn("transaction_type", F.lower(F.col("transaction_type")))
        .withColumn("currency", F.upper(F.col("currency")))
        .withColumn(
            "risk_level",
            F.when(F.col("risk_level").isNotNull(), F.upper(F.col("risk_level")))
            .when(F.col("fraud_score") >= 85.0, F.lit("CRITICAL"))
            .when(F.col("fraud_score") >= 60.0, F.lit("HIGH"))
            .when(F.col("fraud_score") >= 30.0, F.lit("MEDIUM"))
            .otherwise(F.lit("LOW")),
        )
        .withColumn(
            "is_flagged",
            F.coalesce(F.col("is_flagged"), F.col("risk_level").isin(["HIGH", "CRITICAL"])),
        )
    )


def deduplicate_transactions(df: DataFrame) -> tuple[DataFrame, DataFrame]:
    """Deterministically deduplicate by transaction_id.

    Returns (deduped_df, duplicates_df). Records with null transaction_id are kept
    in deduped_df so the Data Quality engine can reject and quarantine them explicitly.
    """
    null_id_df = df.filter(F.col("transaction_id").isNull() | (F.col("transaction_id") == ""))
    non_null_df = df.filter(F.col("transaction_id").isNotNull() & (F.col("transaction_id") != ""))

    win = Window.partitionBy("transaction_id").orderBy(
        F.col("created_at_utc").desc_nulls_last(),
        F.col("ingestion_timestamp").desc_nulls_last(),
    )
    ranked = non_null_df.withColumn("_rn", F.row_number().over(win))
    deduped = ranked.filter(F.col("_rn") == 1).drop("_rn").unionByName(null_id_df)
    duplicates = ranked.filter(F.col("_rn") > 1).drop("_rn")
    return deduped, duplicates
