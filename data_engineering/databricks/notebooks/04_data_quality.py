# Databricks notebook source
# COMMAND ----------
# 04_data_quality.py — FinMind Data Quality & Watermark Advancement Gate

dbutils.widgets.text("batch_id", "")
dbutils.widgets.text("env", "azure")
dbutils.widgets.text("min_quality_score", "95.0")

batch_id = dbutils.widgets.get("batch_id") or dbutils.jobs.taskValues.get(
    taskKey="bronze_ingestion", key="batch_id", default=""
)
env = dbutils.widgets.get("env")
min_quality_score = float(dbutils.widgets.get("min_quality_score"))

# COMMAND ----------
from data_engineering.config.settings import get_de_config
from data_engineering.ingestion.watermark import WatermarkStore
from data_engineering.quality.quality_report import QualityReport
from data_engineering.storage.storage_factory import get_storage

cfg = get_de_config(env)
storage = get_storage(cfg)

report = QualityReport.model_validate(storage.read_json(f"metadata/quality_reports/{batch_id}.json"))
print(f"Quality Score for {batch_id}: {report.quality_score}% (threshold={min_quality_score}%)")

if report.quality_score < min_quality_score:
    raise RuntimeError(
        f"Data quality gate failed for batch {batch_id}: "
        f"score={report.quality_score}% < {min_quality_score}%"
    )

wm_store = WatermarkStore(storage)
batch = wm_store.get_batch(batch_id)
if batch and batch.watermark_to and batch.last_id_to:
    wm_store.advance_watermark(
        source_name=batch.source_name,
        last_occurred_at=batch.watermark_to,
        last_id=batch.last_id_to,
        batch_id=batch_id,
    )
    print(f"Watermark advanced to {batch.watermark_to.isoformat()}")
