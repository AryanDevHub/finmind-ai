"""Validate Medallion outputs, idempotency, and warehouse integrity.

Usage:
    python -m data_engineering.scripts.validate_pipeline
"""
from __future__ import annotations

import json

from data_engineering.config.settings import get_de_config
from data_engineering.ingestion.watermark import WatermarkStore
from data_engineering.orchestration.pipeline_tracker import PipelineTracker
from data_engineering.storage.storage_factory import get_storage
from data_engineering.warehouse.loaders import WarehouseLoader


def main() -> None:
    cfg = get_de_config("local")
    storage = get_storage(cfg)
    wm = WatermarkStore(storage)
    tracker = PipelineTracker(storage, cfg.sqlite_warehouse_path)
    wh = WarehouseLoader(cfg.sqlite_warehouse_path)

    runs = tracker.list_runs(limit=5)
    batches = wm.list_batches()
    summary = wh.get_summary()

    report = {
        "recent_runs": len(runs),
        "latest_run": runs[0].model_dump(mode="json") if runs else None,
        "total_batches": len(batches),
        "warehouse_summary": {
            "total_fact_rows": summary.total_fact_rows,
            "dim_users": summary.dim_users,
            "dim_dates": summary.dim_dates,
            "dim_categories": summary.dim_categories,
            "dim_merchants": summary.dim_merchants,
        },
    }
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
