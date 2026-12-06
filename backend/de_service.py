"""de_service.py — Read-only PostgreSQL analytical query service for Data Engineering endpoints."""
from __future__ import annotations

import json
import logging
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.de_schemas import (
    CategorySpendingOut,
    DailyTransactionMetricOut,
    DataQualityOut,
    DEHealthOut,
    DEOverviewOut,
    FraudTrendOut,
    MonthlyTransactionMetricOut,
    PipelineRunOut,
    WarehouseSummaryOut,
)
from backend.settings import REPO_ROOT

log = logging.getLogger("finmind.de")

_QUALITY_DIR = REPO_ROOT / "data_engineering" / "local_lake" / "finmind-data" / "metadata" / "quality_reports"


async def _set_readonly(session: AsyncSession) -> None:
    await session.execute(text("SET TRANSACTION READ ONLY"))


def _row_to_run(row: Any) -> PipelineRunOut:
    return PipelineRunOut(
        pipeline_run_id=row.pipeline_run_id,
        batch_id=row.batch_id,
        pipeline_name=row.pipeline_name,
        execution_status=row.execution_status,
        start_time=row.start_time,
        end_time=row.end_time,
        records_extracted=int(row.records_extracted or 0),
        records_processed=int(row.records_processed or 0),
        records_rejected=int(row.records_rejected or 0),
        records_written=int(row.records_written or 0),
        execution_duration=float(row.execution_duration or 0.0),
        error_message=row.error_message,
        execution_environment=row.execution_environment,
        source_watermark=row.source_watermark,
        target_watermark=row.target_watermark,
        quality_score=float(row.quality_score) if row.quality_score is not None else None,
    )


async def list_pipeline_runs(
    session: AsyncSession,
    *,
    limit: int = 20,
    offset: int = 0,
    status_filter: str | None = None,
) -> list[PipelineRunOut]:
    try:
        await _set_readonly(session)
        sql = """
            SELECT pipeline_run_id, batch_id, pipeline_name, execution_status,
                   start_time, end_time, records_extracted, records_processed,
                   records_rejected, records_written, execution_duration,
                   error_message, execution_environment, source_watermark,
                   target_watermark, quality_score
            FROM analytics_meta.pipeline_runs
        """
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if status_filter:
            sql += " WHERE execution_status = :status_filter"
            params["status_filter"] = status_filter
        sql += " ORDER BY start_time DESC LIMIT :limit OFFSET :offset"
        rows = (await session.execute(text(sql), params)).all()
        return [_row_to_run(r) for r in rows]
    except SQLAlchemyError:
        await session.rollback()
        log.debug("analytics_meta.pipeline_runs unavailable", exc_info=True)
        return []


async def get_overview(session: AsyncSession) -> DEOverviewOut:
    try:
        await _set_readonly(session)
        agg = (
            await session.execute(
                text("""
                    SELECT
                        COUNT(*) AS total_runs,
                        COUNT(*) FILTER (WHERE execution_status = 'FAILED') AS failed_batches,
                        COALESCE(SUM(records_processed), 0) AS total_processed,
                        COALESCE(SUM(records_written), 0) AS total_valid,
                        COALESCE(SUM(records_rejected), 0) AS total_rejected
                    FROM analytics_meta.pipeline_runs
                """)
            )
        ).one()

        latest_row = (
            await session.execute(
                text("""
                    SELECT pipeline_run_id, batch_id, pipeline_name, execution_status,
                           start_time, end_time, records_extracted, records_processed,
                           records_rejected, records_written, execution_duration,
                           error_message, execution_environment, source_watermark,
                           target_watermark, quality_score
                    FROM analytics_meta.pipeline_runs
                    ORDER BY start_time DESC
                    LIMIT 1
                """)
            )
        ).first()

        last_ok_row = (
            await session.execute(
                text("""
                    SELECT pipeline_run_id, batch_id, pipeline_name, execution_status,
                           start_time, end_time, records_extracted, records_processed,
                           records_rejected, records_written, execution_duration,
                           error_message, execution_environment, source_watermark,
                           target_watermark, quality_score
                    FROM analytics_meta.pipeline_runs
                    WHERE execution_status = 'COMPLETED'
                    ORDER BY start_time DESC
                    LIMIT 1
                """)
            )
        ).first()

        total_runs = int(agg.total_runs or 0)
        latest = _row_to_run(latest_row) if latest_row else None
        last_ok = _row_to_run(last_ok_row) if last_ok_row else None
        return DEOverviewOut(
            has_runs=total_runs > 0,
            last_successful_run=last_ok,
            latest_run=latest,
            total_runs=total_runs,
            failed_batches=int(agg.failed_batches or 0),
            total_records_processed=int(agg.total_processed or 0),
            total_valid_records=int(agg.total_valid or 0),
            total_rejected_records=int(agg.total_rejected or 0),
            latest_quality_score=last_ok.quality_score if last_ok else None,
        )
    except SQLAlchemyError:
        await session.rollback()
        return DEOverviewOut(has_runs=False)


async def get_data_quality(session: AsyncSession, *, batch_id: str | None = None) -> DataQualityOut | None:
    # 1. Check local quality report JSON artifact if present
    if batch_id:
        safe_id = Path(batch_id).name
        p = _QUALITY_DIR / f"{safe_id}.json"
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            return DataQualityOut(**{k: data[k] for k in DataQualityOut.model_fields if k in data})

    # 2. Query PostgreSQL pipeline_runs for latest completed run
    try:
        await _set_readonly(session)
        sql = """
            SELECT batch_id, execution_status, end_time, start_time, execution_duration,
                   records_extracted, records_processed, records_rejected, records_written,
                   quality_score
            FROM analytics_meta.pipeline_runs
        """
        params: dict[str, Any] = {}
        if batch_id:
            sql += " WHERE batch_id = :batch_id"
            params["batch_id"] = batch_id
        else:
            sql += " WHERE execution_status = 'COMPLETED'"
        sql += " ORDER BY start_time DESC LIMIT 1"

        row = (await session.execute(text(sql), params)).first()
        if row is not None:
            safe_id = Path(row.batch_id).name
            p = _QUALITY_DIR / f"{safe_id}.json"
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
                return DataQualityOut(**{k: data[k] for k in DataQualityOut.model_fields if k in data})

            extracted = int(row.records_extracted or 0)
            valid = int(row.records_written or 0)
            rejected = int(row.records_rejected or 0)
            processed = int(row.records_processed or (valid + rejected))
            dups = max(extracted - processed, 0)
            score = float(row.quality_score) if row.quality_score is not None else (
                round((valid / max(processed, 1)) * 100.0, 2)
            )
            return DataQualityOut(
                batch_id=row.batch_id,
                pipeline_status=row.execution_status,
                generated_at=row.end_time or row.start_time,
                processing_duration_seconds=float(row.execution_duration or 0.0),
                total_records=extracted,
                valid_records=valid,
                rejected_records=rejected,
                duplicate_records=dups,
                missing_value_counts={},
                rule_failure_counts={},
                quality_score=score,
                quality_score_formula="(valid_records / max(deduplicated_records, 1)) * 100.0",
            )
    except SQLAlchemyError:
        await session.rollback()

    return None


async def get_daily_transactions(
    session: AsyncSession,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 90,
) -> list[DailyTransactionMetricOut]:
    try:
        await _set_readonly(session)
        sql = """
            SELECT
                d.full_date,
                COUNT(*) AS transaction_count,
                COALESCE(ROUND(SUM(CASE WHEN f.transaction_type = 'expense' THEN f.transaction_amount ELSE 0 END)::numeric, 2), 0) AS total_expense,
                COALESCE(ROUND(SUM(CASE WHEN f.transaction_type = 'income' THEN f.transaction_amount ELSE 0 END)::numeric, 2), 0) AS total_income,
                COALESCE(ROUND(SUM(CASE WHEN f.transaction_type IN ('refund', 'reversal') THEN ABS(f.transaction_amount) ELSE 0 END)::numeric, 2), 0) AS total_refunds,
                COALESCE(SUM(CASE WHEN f.is_flagged THEN 1 ELSE 0 END), 0) AS flagged_count,
                COALESCE(ROUND(AVG(f.fraud_score)::numeric, 2), 0) AS avg_fraud_score
            FROM dw.fact_transactions f
            JOIN dw.dim_date d ON f.date_key = d.date_key
            WHERE 1=1
        """
        params: dict[str, Any] = {"limit": limit}
        if start_date is not None:
            sql += " AND d.full_date >= :start_date"
            params["start_date"] = start_date
        if end_date is not None:
            sql += " AND d.full_date <= :end_date"
            params["end_date"] = end_date
        sql += " GROUP BY d.full_date ORDER BY d.full_date ASC LIMIT :limit"

        rows = (await session.execute(text(sql), params)).all()
        return [
            DailyTransactionMetricOut(
                full_date=r.full_date,
                transaction_count=int(r.transaction_count),
                total_expense=float(r.total_expense),
                total_income=float(r.total_income),
                total_refunds=float(r.total_refunds),
                flagged_count=int(r.flagged_count),
                avg_fraud_score=float(r.avg_fraud_score),
            )
            for r in rows
        ]
    except SQLAlchemyError:
        await session.rollback()
        return []


async def get_monthly_transactions(session: AsyncSession, *, limit: int = 24) -> list[MonthlyTransactionMetricOut]:
    try:
        await _set_readonly(session)
        rows = (
            await session.execute(
                text("""
                    SELECT
                        TO_CHAR(d.full_date, 'YYYY-MM') AS year_month,
                        COUNT(*) AS transaction_count,
                        COUNT(DISTINCT f.user_key) AS active_users,
                        COALESCE(ROUND(SUM(CASE WHEN f.transaction_type = 'expense' THEN f.transaction_amount ELSE 0 END)::numeric, 2), 0) AS total_expense,
                        COALESCE(ROUND(SUM(CASE WHEN f.transaction_type = 'income' THEN f.transaction_amount ELSE 0 END)::numeric, 2), 0) AS total_income,
                        COALESCE(SUM(CASE WHEN f.is_flagged THEN 1 ELSE 0 END), 0) AS flagged_count,
                        COALESCE(ROUND(AVG(f.fraud_score)::numeric, 2), 0) AS avg_fraud_score
                    FROM dw.fact_transactions f
                    JOIN dw.dim_date d ON f.date_key = d.date_key
                    GROUP BY 1
                    ORDER BY 1 ASC
                    LIMIT :limit
                """),
                {"limit": limit},
            )
        ).all()
        return [
            MonthlyTransactionMetricOut(
                year_month=r.year_month,
                transaction_count=int(r.transaction_count),
                active_users=int(r.active_users),
                total_expense=float(r.total_expense),
                total_income=float(r.total_income),
                flagged_count=int(r.flagged_count),
                avg_fraud_score=float(r.avg_fraud_score),
            )
            for r in rows
        ]
    except SQLAlchemyError:
        await session.rollback()
        return []


async def get_category_spending(session: AsyncSession) -> list[CategorySpendingOut]:
    try:
        await _set_readonly(session)
        rows = (
            await session.execute(
                text("""
                    WITH cat_agg AS (
                        SELECT
                            c.category_name,
                            COUNT(*) AS transaction_count,
                            COALESCE(ROUND(SUM(f.transaction_amount)::numeric, 2), 0) AS net_amount,
                            COALESCE(ROUND(AVG(f.transaction_amount)::numeric, 2), 0) AS avg_amount,
                            COALESCE(SUM(CASE WHEN f.is_flagged THEN 1 ELSE 0 END), 0) AS flagged_count
                        FROM dw.fact_transactions f
                        JOIN dw.dim_category c ON f.category_key = c.category_key
                        GROUP BY c.category_name
                    )
                    SELECT
                        category_name,
                        transaction_count,
                        net_amount,
                        avg_amount,
                        flagged_count,
                        ROUND((transaction_count::numeric / NULLIF(SUM(transaction_count) OVER (), 0)) * 100, 2) AS share_pct
                    FROM cat_agg
                    ORDER BY transaction_count DESC
                """)
            )
        ).all()
        return [
            CategorySpendingOut(
                category_name=r.category_name,
                transaction_count=int(r.transaction_count),
                net_amount=float(r.net_amount),
                avg_amount=float(r.avg_amount),
                flagged_count=int(r.flagged_count),
                share_pct=float(r.share_pct or 0.0),
            )
            for r in rows
        ]
    except SQLAlchemyError:
        await session.rollback()
        return []


async def get_fraud_trends(session: AsyncSession, *, limit: int = 180) -> list[FraudTrendOut]:
    try:
        await _set_readonly(session)
        rows = (
            await session.execute(
                text("""
                    SELECT
                        d.full_date,
                        f.risk_level,
                        COUNT(*) AS transaction_count,
                        COALESCE(SUM(CASE WHEN f.is_flagged THEN 1 ELSE 0 END), 0) AS flagged_count,
                        COALESCE(ROUND(SUM(CASE WHEN f.is_flagged THEN ABS(f.transaction_amount) ELSE 0 END)::numeric, 2), 0) AS flagged_amount,
                        COALESCE(ROUND(AVG(f.fraud_score)::numeric, 2), 0) AS avg_fraud_score
                    FROM dw.fact_transactions f
                    JOIN dw.dim_date d ON f.date_key = d.date_key
                    GROUP BY d.full_date, f.risk_level
                    ORDER BY d.full_date ASC, f.risk_level ASC
                    LIMIT :limit
                """),
                {"limit": limit},
            )
        ).all()
        return [
            FraudTrendOut(
                full_date=r.full_date,
                risk_level=r.risk_level,
                transaction_count=int(r.transaction_count),
                flagged_count=int(r.flagged_count),
                flagged_amount=float(r.flagged_amount),
                avg_fraud_score=float(r.avg_fraud_score),
            )
            for r in rows
        ]
    except SQLAlchemyError:
        await session.rollback()
        return []


async def get_warehouse_summary(session: AsyncSession) -> WarehouseSummaryOut:
    try:
        await _set_readonly(session)
        row = (
            await session.execute(
                text("""
                    SELECT
                        (SELECT COUNT(*) FROM dw.fact_transactions) AS total_fact_rows,
                        (SELECT COUNT(*) FROM dw.dim_user) AS dim_users,
                        (SELECT COUNT(*) FROM dw.dim_date) AS dim_dates,
                        (SELECT COUNT(*) FROM dw.dim_category) AS dim_categories,
                        (SELECT COUNT(*) FROM dw.dim_merchant) AS dim_merchants
                """)
            )
        ).one()
        return WarehouseSummaryOut(
            backend="postgresql",
            total_fact_rows=int(row.total_fact_rows or 0),
            dim_users=int(row.dim_users or 0),
            dim_dates=int(row.dim_dates or 0),
            dim_categories=int(row.dim_categories or 0),
            dim_merchants=int(row.dim_merchants or 0),
        )
    except SQLAlchemyError:
        await session.rollback()
        return WarehouseSummaryOut(backend="postgresql")


async def check_de_health(session: AsyncSession, redis: Any) -> DEHealthOut:
    dw_ready = False
    try:
        await _set_readonly(session)
        await session.execute(text("SELECT 1 FROM analytics_meta.pipeline_runs LIMIT 1"))
        dw_ready = True
    except SQLAlchemyError:
        await session.rollback()
        dw_ready = False

    redis_ready = False
    try:
        redis_ready = bool(await redis.ping())
    except Exception:
        redis_ready = False

    azure_configured = bool(os.getenv("AZURE_STORAGE_ACCOUNT_NAME", "").strip())
    return DEHealthOut(
        status="healthy" if (dw_ready and redis_ready) else "degraded",
        postgres_dw_ready=dw_ready,
        redis_ready=redis_ready,
        azure_configured=azure_configured,
    )


async def record_queued_run(
    session: AsyncSession,
    *,
    pipeline_run_id: str,
    batch_id: str,
    user_id: Any,
    environment: str = "local",
) -> None:
    """Persist initial QUEUED state in analytics_meta.pipeline_runs if the schema exists."""
    try:
        await session.execute(
            text("""
                INSERT INTO analytics_meta.pipeline_runs (
                    pipeline_run_id, batch_id, pipeline_name, execution_status,
                    start_time, execution_environment, triggered_by_user_id
                ) VALUES (
                    :run_id, :batch_id, 'FinMind_Transaction_ETL', 'QUEUED',
                    :start_time, :env, :user_id
                )
            """),
            {
                "run_id": pipeline_run_id,
                "batch_id": batch_id,
                "start_time": datetime.now(timezone.utc),
                "env": environment,
                "user_id": user_id,
            },
        )
        await session.commit()
    except SQLAlchemyError:
        await session.rollback()
        log.warning("Could not insert QUEUED pipeline_run into analytics_meta.pipeline_runs", exc_info=True)


async def batch_exists(session: AsyncSession, batch_id: str) -> bool:
    try:
        await _set_readonly(session)
        val = (
            await session.execute(
                text("SELECT 1 FROM analytics_meta.pipeline_runs WHERE batch_id = :batch_id LIMIT 1"),
                {"batch_id": batch_id},
            )
        ).scalar_one_or_none()
        return val is not None
    except SQLAlchemyError:
        await session.rollback()
        return False
