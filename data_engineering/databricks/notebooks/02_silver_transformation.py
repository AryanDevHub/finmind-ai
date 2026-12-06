# Databricks notebook source
# COMMAND ----------
# 02_silver_transformation.py — FinMind Silver Layer Transformation & Delta MERGE

dbutils.widgets.text("batch_id", "")
dbutils.widgets.text("env", "azure")

batch_id = dbutils.widgets.get("batch_id") or dbutils.jobs.taskValues.get(
    taskKey="bronze_ingestion", key="batch_id", default=""
)
env = dbutils.widgets.get("env")

if not batch_id:
    raise ValueError("batch_id widget or upstream taskValue is required.")

# COMMAND ----------
from pyspark.sql import functions as F

from data_engineering.config.settings import get_de_config
from data_engineering.spark.incremental_processing import read_table
from data_engineering.spark.silver import process_silver
from data_engineering.storage.storage_factory import get_storage

cfg = get_de_config(env)
storage = get_storage(cfg)

bronze_uri = storage.resolve_uri("bronze", "transactions")
bronze_df = read_table(spark, bronze_uri, enable_delta=True).filter(F.col("batch_id") == batch_id)

silver_res = process_silver(
    spark,
    bronze_df,
    storage,
    batch_id=batch_id,
    enable_delta=True,
)

dbutils.jobs.taskValues.set(key="silver_uri", value=silver_res.silver_uri)
dbutils.jobs.taskValues.set(key="valid_records", value=silver_res.quality_report.valid_records)
dbutils.jobs.taskValues.set(key="rejected_records", value=silver_res.quality_report.rejected_records)
print(
    f"Silver complete: batch_id={batch_id}, valid={silver_res.quality_report.valid_records}, "
    f"rejected={silver_res.quality_report.rejected_records}"
)
