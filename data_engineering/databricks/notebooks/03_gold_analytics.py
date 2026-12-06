# Databricks notebook source
# COMMAND ----------
# 03_gold_analytics.py — FinMind Gold Layer Aggregations (Delta Lake)

dbutils.widgets.text("env", "azure")
env = dbutils.widgets.get("env")

# COMMAND ----------
from data_engineering.config.settings import get_de_config
from data_engineering.spark.gold import build_gold_layer
from data_engineering.storage.storage_factory import get_storage

cfg = get_de_config(env)
storage = get_storage(cfg)

gold_res = build_gold_layer(spark, storage, enable_delta=True)
print(f"Gold analytics complete: {gold_res.row_counts}")
