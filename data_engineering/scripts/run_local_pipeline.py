"""Run the complete local FinMind Medallion ETL pipeline.

Usage:
    python -m data_engineering.scripts.run_local_pipeline --records 100000
"""
from __future__ import annotations

import argparse
import json

from data_engineering.orchestration.job_runner import run_job


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FinMind local Medallion ETL pipeline.")
    parser.add_argument("--source", choices=["synthetic", "csv", "postgres"], default="synthetic")
    parser.add_argument("--records", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--csv-path", type=str, default=None)
    args = parser.parse_args()

    res = run_job(
        env="local",
        source=args.source,
        num_records=args.records,
        seed=args.seed,
        csv_path=args.csv_path,
    )
    summary = {
        "pipeline_run_id": res.run_record.pipeline_run_id,
        "batch_id": res.run_record.batch_id,
        "status": res.run_record.execution_status,
        "duration_seconds": res.run_record.execution_duration,
        "records_extracted": res.run_record.records_extracted,
        "valid_records": res.quality_report.valid_records,
        "rejected_records": res.quality_report.rejected_records,
        "duplicate_records": res.quality_report.duplicate_records,
        "quality_score": res.quality_report.quality_score,
        "gold_tables": res.gold_result.row_counts,
        "warehouse": {
            "total_fact_rows": res.warehouse_result.total_fact_rows,
            "dim_users": res.warehouse_result.dim_users,
            "dim_dates": res.warehouse_result.dim_dates,
            "dim_categories": res.warehouse_result.dim_categories,
            "dim_merchants": res.warehouse_result.dim_merchants,
        },
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
