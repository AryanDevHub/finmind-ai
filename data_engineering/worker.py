"""worker.py — Isolated Celery worker entrypoint for the `data_engineering` queue (Phase 9 fix).

Keeps the Data Engineering runtime 100% decoupled from `backend/tasks.py`, `fastapi`,
`torch`, `sentence_transformers`, `ml_models`, `lightgbm`, and `onnxruntime`.
Start with:
    celery -A data_engineering.worker worker -l INFO --concurrency 1 -Q data_engineering -n de_worker@%h
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

from celery import Celery

log = logging.getLogger("finmind.de.worker")

_broker_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
de_celery_app = Celery("finmind-de", broker=_broker_url)
de_celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_default_queue="data_engineering",
    task_routes={"finmind.run_de_pipeline": {"queue": "data_engineering"}},
    task_time_limit=1800,
    task_soft_time_limit=1500,
    broker_connection_retry_on_startup=True,
    enable_utc=True,
)


@de_celery_app.task(name="finmind.run_de_pipeline")
def run_de_pipeline(payload: dict[str, Any]) -> dict[str, Any]:
    """Execute Medallion ETL only when `DE_EXECUTION_ENABLED=true` inside the isolated DE worker."""
    run_id = str(payload.get("pipeline_run_id", "unknown"))
    batch_id = str(payload.get("batch_id", "unknown"))
    enabled = os.getenv("DE_EXECUTION_ENABLED", "false").strip().lower() in ("1", "true", "yes")
    if not enabled:
        msg = "DE_EXECUTION_ENABLED is false in de_worker; refusing pipeline execution."
        log.warning("%s (run_id=%s)", msg, run_id)
        return {"pipeline_run_id": run_id, "batch_id": batch_id, "status": "FAILED", "reason": msg}

    from data_engineering.config.settings import get_de_config
    from data_engineering.orchestration.pipeline import FinMindETLPipeline

    mode = payload.get("mode", "run")
    cfg = get_de_config(os.getenv("DE_ENV", "local"))
    pipeline = FinMindETLPipeline(config=cfg)
    if mode == "retry":
        res = pipeline.rerun_bronze_batch(batch_id)
    elif mode == "backfill":
        start_dt = datetime.fromisoformat(payload["start_date"]).replace(tzinfo=timezone.utc)
        end_dt = datetime.fromisoformat(payload["end_date"]).replace(tzinfo=timezone.utc)
        res = pipeline.run(
            source=payload.get("source", "synthetic"),
            num_records=int(payload.get("num_records", 25_000)),
            backfill_start=start_dt,
            backfill_end=end_dt,
            batch_id=batch_id,
            advance_watermark=False,
        )
    else:
        res = pipeline.run(
            source=payload.get("source", "synthetic"),
            num_records=int(payload.get("num_records", 25_000)),
            batch_id=batch_id,
            advance_watermark=True,
        )
    return {
        "pipeline_run_id": run_id,
        "batch_id": batch_id,
        "status": "COMPLETED",
        "result": str(res),
    }
