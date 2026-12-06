"""de_schemas.py — Pydantic v2 schemas for the Data Engineering Analytics & Pipeline API."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PipelineRunOut(BaseModel):
    pipeline_run_id: str
    batch_id: str
    pipeline_name: str
    execution_status: str
    start_time: datetime
    end_time: datetime | None = None
    records_extracted: int = 0
    records_processed: int = 0
    records_rejected: int = 0
    records_written: int = 0
    execution_duration: float = 0.0
    error_message: str | None = None
    execution_environment: str = "local"
    source_watermark: datetime | None = None
    target_watermark: datetime | None = None
    quality_score: float | None = None


class DEOverviewOut(BaseModel):
    has_runs: bool
    last_successful_run: PipelineRunOut | None = None
    latest_run: PipelineRunOut | None = None
    total_runs: int = 0
    failed_batches: int = 0
    total_records_processed: int = 0
    total_valid_records: int = 0
    total_rejected_records: int = 0
    latest_quality_score: float | None = None


class DataQualityOut(BaseModel):
    batch_id: str
    pipeline_status: str
    generated_at: datetime
    processing_duration_seconds: float
    total_records: int
    valid_records: int
    rejected_records: int
    duplicate_records: int
    missing_value_counts: dict[str, int]
    rule_failure_counts: dict[str, int]
    quality_score: float
    quality_score_formula: str


class DailyTransactionMetricOut(BaseModel):
    full_date: date
    transaction_count: int
    total_expense: float
    total_income: float
    total_refunds: float
    flagged_count: int
    avg_fraud_score: float


class MonthlyTransactionMetricOut(BaseModel):
    year_month: str
    transaction_count: int
    active_users: int
    total_expense: float
    total_income: float
    flagged_count: int
    avg_fraud_score: float


class CategorySpendingOut(BaseModel):
    category_name: str
    transaction_count: int
    net_amount: float
    avg_amount: float
    flagged_count: int
    share_pct: float


class FraudTrendOut(BaseModel):
    full_date: date
    risk_level: str
    transaction_count: int
    flagged_count: int
    flagged_amount: float
    avg_fraud_score: float


class WarehouseSummaryOut(BaseModel):
    backend: str = "postgresql"
    total_fact_rows: int = 0
    dim_users: int = 0
    dim_dates: int = 0
    dim_categories: int = 0
    dim_merchants: int = 0


class DEHealthOut(BaseModel):
    status: Literal["healthy", "degraded"]
    postgres_dw_ready: bool
    redis_ready: bool
    azure_configured: bool


class PipelineTriggerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["synthetic", "postgres"] = "synthetic"
    num_records: int = Field(default=10_000, ge=100, le=250_000)


class BackfillRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["synthetic", "postgres"] = "synthetic"
    start_date: date
    end_date: date
    num_records: int = Field(default=25_000, ge=100, le=250_000)


class PipelineTriggerResponse(BaseModel):
    status: Literal["queued"] = "queued"
    pipeline_run_id: str
    batch_id: str
    message: str
