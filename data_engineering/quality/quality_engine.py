"""PySpark Data Quality Engine: evaluates rules, splits valid/quarantined, and computes metrics."""
from __future__ import annotations

from dataclasses import dataclass

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from data_engineering.quality.validation_rules import get_transaction_validation_rules


@dataclass
class QualityValidationResult:
    valid_df: DataFrame
    quarantined_df: DataFrame
    total_records: int
    valid_records: int
    rejected_records: int
    duplicate_records: int
    rule_failure_counts: dict[str, int]
    missing_value_counts: dict[str, int]
    quality_score: float
    quality_score_formula: str


class QualityEngine:
    """Applies declarative validation rules and computes transparent quality metrics."""

    FORMULA = "(valid_records / max(deduplicated_records, 1)) * 100.0"

    def validate(
        self,
        deduped_df: DataFrame,
        *,
        duplicate_count: int = 0,
    ) -> QualityValidationResult:
        rules = get_transaction_validation_rules()

        # Build an array of failed rule codes per row
        reason_cols = [
            F.when(rule.failure_condition, F.lit(rule.code)).otherwise(F.lit(None))
            for rule in rules
        ]
        annotated = deduped_df.withColumn(
            "rejection_reasons",
            F.array_compact(F.array(*reason_cols)),
        ).cache()

        # Compute aggregate metrics in a single Spark action
        agg_exprs = [
            F.count(F.lit(1)).alias("_total"),
            F.sum(F.when(F.size("rejection_reasons") == 0, 1).otherwise(0)).alias("_valid"),
            F.sum(F.when(F.size("rejection_reasons") > 0, 1).otherwise(0)).alias("_rejected"),
        ]
        for rule in rules:
            agg_exprs.append(
                F.sum(F.when(F.array_contains(F.col("rejection_reasons"), rule.code), 1).otherwise(0)).alias(
                    f"rule__{rule.code}"
                )
            )
        for col_name in ("transaction_id", "pseudonymous_user_id", "merchant", "amount", "currency", "occurred_at_utc"):
            if col_name in annotated.columns:
                agg_exprs.append(
                    F.sum(F.when(F.col(col_name).isNull(), 1).otherwise(0)).alias(f"null__{col_name}")
                )

        metrics_row = annotated.agg(*agg_exprs).collect()[0].asDict()
        dedup_total = int(metrics_row["_total"] or 0)
        valid_count = int(metrics_row["_valid"] or 0)
        rejected_count = int(metrics_row["_rejected"] or 0)

        rule_failures = {
            k.removeprefix("rule__"): int(v or 0)
            for k, v in metrics_row.items()
            if k.startswith("rule__") and int(v or 0) > 0
        }
        missing_counts = {
            k.removeprefix("null__"): int(v or 0)
            for k, v in metrics_row.items()
            if k.startswith("null__") and int(v or 0) > 0
        }

        quality_score = round((valid_count / dedup_total) * 100.0, 2) if dedup_total > 0 else 100.0

        valid_df = annotated.filter(F.size("rejection_reasons") == 0).drop("rejection_reasons")
        quarantined_df = annotated.filter(F.size("rejection_reasons") > 0)

        return QualityValidationResult(
            valid_df=valid_df,
            quarantined_df=quarantined_df,
            total_records=dedup_total + duplicate_count,
            valid_records=valid_count,
            rejected_records=rejected_count,
            duplicate_records=duplicate_count,
            rule_failure_counts=rule_failures,
            missing_value_counts=missing_counts,
            quality_score=quality_score,
            quality_score_formula=self.FORMULA,
        )
