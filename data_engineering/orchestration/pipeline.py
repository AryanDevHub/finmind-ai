"""End-to-end FinMind Medallion ETL Pipeline orchestrator."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from data_engineering.config.settings import DEConfig, get_de_config
from data_engineering.ingestion.ingestion_manager import IngestionManager
from data_engineering.orchestration.pipeline_tracker import PipelineRunRecord, PipelineTracker
from data_engineering.quality.quality_report import QualityReport
from data_engineering.spark.bronze import write_bronze
from data_engineering.spark.gold import GoldResult, build_gold_layer
from data_engineering.spark.incremental_processing import read_table
from data_engineering.spark.silver import process_silver
from data_engineering.spark.spark_session import get_spark_session
from data_engineering.storage.base import StorageBackend
from data_engineering.storage.storage_factory import get_storage
from data_engineering.warehouse.loaders import WarehouseLoadResult, WarehouseLoader


@dataclass
class PipelineExecutionResult:
    run_record: PipelineRunRecord
    quality_report: QualityReport
    gold_result: GoldResult
    warehouse_result: WarehouseLoadResult
    bronze_uri: str
    silver_uri: str


class FinMindETLPipeline:
    """Runs Ingestion -> Bronze -> Silver -> Quality/Quarantine -> Gold -> Warehouse -> Watermark."""

    def __init__(
        self,
        config: DEConfig | None = None,
        storage: StorageBackend | None = None,
        spark: SparkSession | None = None,
    ) -> None:
        self.config = config or get_de_config()
        self.storage = storage or get_storage(self.config)
        self._external_spark = spark
        self.ingestion = IngestionManager(self.config, self.storage)
        self.tracker = PipelineTracker(self.storage, self.config.sqlite_warehouse_path)
        self.warehouse = WarehouseLoader(self.config.sqlite_warehouse_path)

    def run(
        self,
        *,
        source: Literal["synthetic", "csv", "postgres"] = "synthetic",
        csv_path: str | Path | None = None,
        num_records: int = 100_000,
        seed: int = 42,
        incremental: bool = True,
        backfill_start: datetime | None = None,
        backfill_end: datetime | None = None,
        batch_id: str | None = None,
        advance_watermark: bool = True,
    ) -> PipelineExecutionResult:
        t0 = time.perf_counter()
        run_id = f"run_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
        spark = self._external_spark or get_spark_session(self.config)
        enable_delta = self.config.spark.enable_delta

        ing = self.ingestion.ingest(
            source=source,
            csv_path=csv_path,
            num_records=num_records,
            seed=seed,
            incremental=incremental,
            backfill_start=backfill_start,
            backfill_end=backfill_end,
            batch_id=batch_id,
        )

        run_rec = PipelineRunRecord(
            pipeline_run_id=run_id,
            batch_id=ing.batch_id,
            execution_status="RUNNING",
            start_time=datetime.now(timezone.utc),
            records_extracted=ing.records_extracted,
            execution_environment=self.config.environment,
            source_watermark=ing.watermark_from,
            target_watermark=ing.watermark_to,
        )
        self.tracker.save_run(run_rec)

        try:
            # 1. Bronze (append-only)
            bronze_df, bronze_uri = write_bronze(
                spark,
                ing.dataframe,
                self.storage,
                batch_id=ing.batch_id,
                source_system=source,
                enable_delta=enable_delta,
            )

            # 2. Silver + Quality + Quarantine + Idempotent Upsert
            silver_res = process_silver(
                spark,
                bronze_df,
                self.storage,
                batch_id=ing.batch_id,
                enable_delta=enable_delta,
            )

            # 3. Gold Aggregations from authoritative Silver
            gold_res = build_gold_layer(spark, self.storage, enable_delta=enable_delta)

            # 4. Analytical Data Warehouse load (only the newly processed batch rows from Silver)
            silver_all_df = read_table(spark, silver_res.silver_uri, enable_delta=enable_delta)
            batch_silver_pdf = silver_all_df.filter(F.col("batch_id") == ing.batch_id).toPandas()
            wh_res = self.warehouse.load_from_pandas(batch_silver_pdf)

            # 5. Advance watermark & mark batch COMPLETED only after all durable writes succeed
            if advance_watermark and ing.watermark_to is not None and ing.last_id_to is not None:
                self.ingestion.watermarks.advance_watermark(
                    source_name=source,
                    last_occurred_at=ing.watermark_to,
                    last_id=ing.last_id_to,
                    batch_id=ing.batch_id,
                )

            batch_rec = self.ingestion.watermarks.get_batch(ing.batch_id)
            if batch_rec is not None:
                batch_rec.status = "COMPLETED"
                batch_rec.completed_at = datetime.now(timezone.utc)
                batch_rec.bronze_uri = bronze_uri
                self.ingestion.watermarks.save_batch(batch_rec)

            run_rec.execution_status = "COMPLETED"
            run_rec.end_time = datetime.now(timezone.utc)
            run_rec.records_processed = silver_res.quality_report.valid_records + silver_res.quality_report.rejected_records
            run_rec.records_rejected = silver_res.quality_report.rejected_records
            run_rec.records_written = silver_res.records_written
            run_rec.execution_duration = round(time.perf_counter() - t0, 3)
            self.tracker.save_run(run_rec)

            return PipelineExecutionResult(
                run_record=run_rec,
                quality_report=silver_res.quality_report,
                gold_result=gold_res,
                warehouse_result=wh_res,
                bronze_uri=bronze_uri,
                silver_uri=silver_res.silver_uri,
            )
        except Exception as exc:
            run_rec.execution_status = "FAILED"
            run_rec.end_time = datetime.now(timezone.utc)
            run_rec.execution_duration = round(time.perf_counter() - t0, 3)
            run_rec.error_message = str(exc)
            self.tracker.save_run(run_rec)

            batch_rec = self.ingestion.watermarks.get_batch(ing.batch_id)
            if batch_rec is not None:
                batch_rec.status = "FAILED"
                batch_rec.completed_at = datetime.now(timezone.utc)
                batch_rec.error_message = str(exc)
                self.ingestion.watermarks.save_batch(batch_rec)
            raise

    def rerun_bronze_batch(self, batch_id: str) -> PipelineExecutionResult:
        """Idempotently reprocess an existing Bronze batch through Silver -> Gold -> Warehouse."""
        t0 = time.perf_counter()
        run_id = f"retry_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
        spark = self._external_spark or get_spark_session(self.config)
        enable_delta = self.config.spark.enable_delta
        bronze_uri = self.storage.resolve_uri("bronze", "transactions")

        bronze_batch_df = read_table(spark, bronze_uri, enable_delta=enable_delta).filter(F.col("batch_id") == batch_id)
        extracted = bronze_batch_df.count()
        if extracted == 0:
            raise ValueError(f"No Bronze records found for batch_id={batch_id}")

        run_rec = PipelineRunRecord(
            pipeline_run_id=run_id,
            batch_id=batch_id,
            execution_status="RUNNING",
            start_time=datetime.now(timezone.utc),
            records_extracted=extracted,
            execution_environment=self.config.environment,
        )
        self.tracker.save_run(run_rec)

        silver_res = process_silver(spark, bronze_batch_df, self.storage, batch_id=batch_id, enable_delta=enable_delta)
        gold_res = build_gold_layer(spark, self.storage, enable_delta=enable_delta)
        silver_all_df = read_table(spark, silver_res.silver_uri, enable_delta=enable_delta)
        batch_silver_pdf = silver_all_df.filter(F.col("batch_id") == batch_id).toPandas()
        wh_res = self.warehouse.load_from_pandas(batch_silver_pdf)

        run_rec.execution_status = "COMPLETED"
        run_rec.end_time = datetime.now(timezone.utc)
        run_rec.records_processed = silver_res.quality_report.valid_records + silver_res.quality_report.rejected_records
        run_rec.records_rejected = silver_res.quality_report.rejected_records
        run_rec.records_written = silver_res.records_written
        run_rec.execution_duration = round(time.perf_counter() - t0, 3)
        self.tracker.save_run(run_rec)

        return PipelineExecutionResult(
            run_record=run_rec,
            quality_report=silver_res.quality_report,
            gold_result=gold_res,
            warehouse_result=wh_res,
            bronze_uri=bronze_uri,
            silver_uri=silver_res.silver_uri,
        )
