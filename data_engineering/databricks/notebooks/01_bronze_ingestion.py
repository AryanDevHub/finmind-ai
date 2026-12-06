# Databricks notebook source
# COMMAND ----------
# 01_bronze_ingestion.py — FinMind Bronze Layer Ingestion (Azure Databricks)
# Calls reusable data_engineering modules; defaults to synthetic data for cloud demos.

dbutils.widgets.text("batch_id", "")
dbutils.widgets.text("source_system", "synthetic")
dbutils.widgets.text("num_records", "100000")
dbutils.widgets.text("env", "azure")

batch_id = dbutils.widgets.get("batch_id") or None
source_system = dbutils.widgets.get("source_system")
num_records = int(dbutils.widgets.get("num_records"))
env = dbutils.widgets.get("env")

# COMMAND ----------
from data_engineering.config.settings import get_de_config
from data_engineering.ingestion.ingestion_manager import IngestionManager
from data_engineering.spark.bronze import write_bronze
from data_engineering.storage.storage_factory import get_storage

cfg = get_de_config(env)
storage = get_storage(cfg)
manager = IngestionManager(cfg, storage)

ing = manager.ingest(
    source=source_system,  # type: ignore[arg-type]
    num_records=num_records,
    batch_id=batch_id,
)
bronze_df, bronze_uri = write_bronze(
    spark,
    ing.dataframe,
    storage,
    batch_id=ing.batch_id,
    source_system=source_system,
    enable_delta=True,
)

dbutils.jobs.taskValues.set(key="batch_id", value=ing.batch_id)
dbutils.jobs.taskValues.set(key="bronze_uri", value=bronze_uri)
dbutils.jobs.taskValues.set(key="records_extracted", value=ing.records_extracted)
print(f"Bronze ingestion complete: batch_id={ing.batch_id}, records={ing.records_extracted}, uri={bronze_uri}")
