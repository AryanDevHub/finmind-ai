"""Reusable PySpark analytical aggregations for the Gold layer."""
from __future__ import annotations

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F


def compute_daily_analytics(silver_df: DataFrame) -> DataFrame:
    return (
        silver_df.groupBy("occurred_date")
        .agg(
            F.count("*").alias("transaction_count"),
            F.round(F.sum(F.when(F.col("transaction_type") == "expense", F.col("amount")).otherwise(0.0)), 2).alias("total_expense"),
            F.round(F.sum(F.when(F.col("transaction_type") == "income", F.col("amount")).otherwise(0.0)), 2).alias("total_income"),
            F.round(F.sum(F.when(F.col("transaction_type").isin(["refund", "reversal"]), F.abs(F.col("amount"))).otherwise(0.0)), 2).alias("total_refunds"),
            F.sum(F.when(F.col("is_flagged"), 1).otherwise(0)).alias("flagged_count"),
            F.round(F.avg("fraud_score"), 2).alias("avg_fraud_score"),
        )
        .orderBy("occurred_date")
    )


def compute_monthly_analytics(silver_df: DataFrame) -> DataFrame:
    with_month = silver_df.withColumn("year_month", F.date_format(F.col("occurred_at_utc"), "yyyy-MM"))
    return (
        with_month.groupBy("year_month")
        .agg(
            F.count("*").alias("transaction_count"),
            F.countDistinct("pseudonymous_user_id").alias("active_users"),
            F.round(F.sum(F.when(F.col("transaction_type") == "expense", F.col("amount")).otherwise(0.0)), 2).alias("total_expense"),
            F.round(F.sum(F.when(F.col("transaction_type") == "income", F.col("amount")).otherwise(0.0)), 2).alias("total_income"),
            F.sum(F.when(F.col("is_flagged"), 1).otherwise(0)).alias("flagged_count"),
            F.round(F.avg("fraud_score"), 2).alias("avg_fraud_score"),
        )
        .orderBy("year_month")
    )


def compute_category_analytics(silver_df: DataFrame) -> DataFrame:
    agg = (
        silver_df.groupBy("category")
        .agg(
            F.count("*").alias("transaction_count"),
            F.round(F.sum("amount"), 2).alias("net_amount"),
            F.round(F.avg("amount"), 2).alias("avg_amount"),
            F.sum(F.when(F.col("is_flagged"), 1).otherwise(0)).alias("flagged_count"),
        )
    )
    total_win = Window.rowsBetween(Window.unboundedPreceding, Window.unboundedFollowing)
    return agg.withColumn(
        "share_pct",
        F.round(F.col("transaction_count") / F.sum("transaction_count").over(total_win) * 100.0, 2),
    ).orderBy(F.col("transaction_count").desc())


def compute_merchant_analytics(silver_df: DataFrame) -> DataFrame:
    return (
        silver_df.filter(F.col("merchant").isNotNull())
        .groupBy("merchant", "category")
        .agg(
            F.count("*").alias("transaction_count"),
            F.round(F.sum("amount"), 2).alias("total_amount"),
            F.round(F.avg("amount"), 2).alias("avg_amount"),
            F.sum(F.when(F.col("is_flagged"), 1).otherwise(0)).alias("flagged_count"),
            F.round(F.avg("fraud_score"), 2).alias("avg_fraud_score"),
        )
        .orderBy(F.col("transaction_count").desc())
    )


def compute_user_analytics(silver_df: DataFrame) -> DataFrame:
    return (
        silver_df.groupBy("pseudonymous_user_id")
        .agg(
            F.count("*").alias("transaction_count"),
            F.round(F.sum(F.when(F.col("transaction_type") == "expense", F.col("amount")).otherwise(0.0)), 2).alias("total_expense"),
            F.round(F.sum(F.when(F.col("transaction_type") == "income", F.col("amount")).otherwise(0.0)), 2).alias("total_income"),
            F.sum(F.when(F.col("is_flagged"), 1).otherwise(0)).alias("flagged_count"),
            F.round(F.max("fraud_score"), 2).alias("max_fraud_score"),
        )
        .orderBy(F.col("total_expense").desc())
    )


def compute_fraud_trends(silver_df: DataFrame) -> DataFrame:
    return (
        silver_df.groupBy("occurred_date", "risk_level")
        .agg(
            F.count("*").alias("transaction_count"),
            F.sum(F.when(F.col("is_flagged"), 1).otherwise(0)).alias("flagged_count"),
            F.round(F.sum(F.when(F.col("is_flagged"), F.abs(F.col("amount"))).otherwise(0.0)), 2).alias("flagged_amount"),
            F.round(F.avg("fraud_score"), 2).alias("avg_fraud_score"),
        )
        .orderBy("occurred_date", "risk_level")
    )


def compute_fraud_score_distribution(silver_df: DataFrame) -> DataFrame:
    bucketed = silver_df.withColumn(
        "score_bucket",
        F.when(F.col("fraud_score") < 20.0, F.lit("00-20"))
        .when(F.col("fraud_score") < 40.0, F.lit("20-40"))
        .when(F.col("fraud_score") < 60.0, F.lit("40-60"))
        .when(F.col("fraud_score") < 80.0, F.lit("60-80"))
        .otherwise(F.lit("80-100")),
    )
    return (
        bucketed.groupBy("score_bucket")
        .agg(
            F.count("*").alias("transaction_count"),
            F.sum(F.when(F.col("is_flagged"), 1).otherwise(0)).alias("flagged_count"),
        )
        .orderBy("score_bucket")
    )


def compute_transaction_type_summary(silver_df: DataFrame) -> DataFrame:
    return (
        silver_df.groupBy("transaction_type")
        .agg(
            F.count("*").alias("transaction_count"),
            F.round(F.sum("amount"), 2).alias("total_amount"),
            F.round(F.avg("amount"), 2).alias("avg_amount"),
        )
        .orderBy(F.col("transaction_count").desc())
    )
