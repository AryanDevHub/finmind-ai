"""de_router.py — FastAPI router for FinMind Data Engineering analytics & pipeline controls.

All routes expose cross-tenant warehouse-wide analytics or trigger compute jobs,
so every endpoint strictly requires administrator privileges (`require_admin`).
"""
from __future__ import annotations

import asyncio
import importlib.util
import uuid
from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from backend import de_service
from backend.audit import record_audit
from backend.auth import CurrentUser, get_redis, require_admin
from backend.celery_app import celery_app
from backend.database import get_session
from backend.de_schemas import (
    BackfillRequest,
    CategorySpendingOut,
    DailyTransactionMetricOut,
    DataQualityOut,
    DEHealthOut,
    DEOverviewOut,
    FraudTrendOut,
    MonthlyTransactionMetricOut,
    PipelineRunOut,
    PipelineTriggerRequest,
    PipelineTriggerResponse,
    WarehouseSummaryOut,
)
from backend.settings import get_settings

router = APIRouter(prefix="/api/data-engineering", tags=["data-engineering"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]
AdminDep = Annotated[CurrentUser, Depends(require_admin)]

_TRIGGER_LIMIT_PER_5M = 5


def _ensure_de_execution_available() -> None:
    """Explicit execution boundary: reject compute triggers when lean API/worker lacks DE runtime."""
    s = get_settings()
    if not s.de_execution_enabled:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Data engineering execution is disabled in this runtime. Run the isolated data-engineering profile instead.",
        )
    if importlib.util.find_spec("data_engineering") is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Data engineering package is not installed in this deployment image.",
        )


async def _enforce_trigger_rate_limit(redis: Redis, user_id: uuid.UUID) -> None:
    """Fail CLOSED on Redis outage so expensive compute jobs cannot run unthrottled."""
    key = f"de_trigger_rl:{user_id}"
    try:
        async with redis.pipeline(transaction=False) as p:
            p.incr(key)
            p.expire(key, 300, nx=True)
            count, _ = await p.execute()
        if count > _TRIGGER_LIMIT_PER_5M:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Too many pipeline trigger requests. Try again in a few minutes.",
            )
    except RedisError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Rate limiter unavailable; refusing pipeline trigger.",
        ) from None


def _dispatch_de_task(payload: dict) -> None:
    celery_app.send_task("finmind.run_de_pipeline", args=[payload], queue="data_engineering")


@router.get("/overview", response_model=DEOverviewOut)
async def overview(session: SessionDep, admin: AdminDep) -> DEOverviewOut:
    return await de_service.get_overview(session)


@router.get("/pipeline-runs", response_model=list[PipelineRunOut])
async def pipeline_runs(
    session: SessionDep,
    admin: AdminDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    status_filter: Annotated[str | None, Query(pattern="^(QUEUED|RUNNING|COMPLETED|FAILED)$")] = None,
) -> list[PipelineRunOut]:
    return await de_service.list_pipeline_runs(session, limit=limit, offset=offset, status_filter=status_filter)


@router.get("/data-quality", response_model=DataQualityOut | None)
async def data_quality(
    session: SessionDep,
    admin: AdminDep,
    batch_id: Annotated[str | None, Query(max_length=64, pattern=r"^[A-Za-z0-9_-]{1,64}$")] = None,
) -> DataQualityOut | None:
    res = await de_service.get_data_quality(session, batch_id=batch_id)
    if batch_id and res is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Quality report for batch not found")
    return res


@router.get("/transactions/daily", response_model=list[DailyTransactionMetricOut])
async def daily_transactions(
    session: SessionDep,
    admin: AdminDep,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=365)] = 90,
) -> list[DailyTransactionMetricOut]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "start_date must be <= end_date")
    return await de_service.get_daily_transactions(session, start_date=start_date, end_date=end_date, limit=limit)


@router.get("/transactions/monthly", response_model=list[MonthlyTransactionMetricOut])
async def monthly_transactions(
    session: SessionDep,
    admin: AdminDep,
    limit: Annotated[int, Query(ge=1, le=60)] = 24,
) -> list[MonthlyTransactionMetricOut]:
    return await de_service.get_monthly_transactions(session, limit=limit)


@router.get("/category-spending", response_model=list[CategorySpendingOut])
async def category_spending(session: SessionDep, admin: AdminDep) -> list[CategorySpendingOut]:
    return await de_service.get_category_spending(session)


@router.get("/fraud-trends", response_model=list[FraudTrendOut])
async def fraud_trends(
    session: SessionDep,
    admin: AdminDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 180,
) -> list[FraudTrendOut]:
    return await de_service.get_fraud_trends(session, limit=limit)


@router.get("/warehouse-summary", response_model=WarehouseSummaryOut)
async def warehouse_summary(session: SessionDep, admin: AdminDep) -> WarehouseSummaryOut:
    return await de_service.get_warehouse_summary(session)


@router.get("/health", response_model=DEHealthOut)
async def de_health(session: SessionDep, redis: RedisDep, admin: AdminDep) -> DEHealthOut:
    return await de_service.check_de_health(session, redis)


@router.post("/pipeline/run", response_model=PipelineTriggerResponse, status_code=status.HTTP_202_ACCEPTED)
async def trigger_pipeline_run(
    req: PipelineTriggerRequest,
    session: SessionDep,
    redis: RedisDep,
    admin: AdminDep,
) -> PipelineTriggerResponse:
    _ensure_de_execution_available()
    await _enforce_trigger_rate_limit(redis, admin.id)
    now = datetime.now(timezone.utc)
    run_id = f"run_{now.strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
    batch_id = f"batch_{now.strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"

    await de_service.record_queued_run(
        session,
        pipeline_run_id=run_id,
        batch_id=batch_id,
        user_id=admin.id,
        environment=get_settings().environment,
    )
    await asyncio.to_thread(
        _dispatch_de_task,
        {
            "mode": "run",
            "pipeline_run_id": run_id,
            "batch_id": batch_id,
            "source": req.source,
            "num_records": req.num_records,
            "triggered_by_user_id": str(admin.id),
        },
    )
    await record_audit(
        session,
        action="de.pipeline.run",
        resource_type="pipeline_run",
        resource_id=run_id,
        outcome="succeeded",
        actor_user_id=admin.id,
        metadata={"batch_id": batch_id, "source": req.source, "num_records": req.num_records},
    )
    return PipelineTriggerResponse(
        pipeline_run_id=run_id,
        batch_id=batch_id,
        message="Data engineering pipeline queued for asynchronous execution.",
    )


@router.post("/pipeline/backfill", response_model=PipelineTriggerResponse, status_code=status.HTTP_202_ACCEPTED)
async def trigger_backfill(
    req: BackfillRequest,
    session: SessionDep,
    redis: RedisDep,
    admin: AdminDep,
) -> PipelineTriggerResponse:
    if req.start_date > req.end_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "start_date must be <= end_date")
    _ensure_de_execution_available()
    await _enforce_trigger_rate_limit(redis, admin.id)

    now = datetime.now(timezone.utc)
    run_id = f"backfill_{now.strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
    batch_id = f"batch_{now.strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"

    await de_service.record_queued_run(
        session,
        pipeline_run_id=run_id,
        batch_id=batch_id,
        user_id=admin.id,
        environment=get_settings().environment,
    )
    await asyncio.to_thread(
        _dispatch_de_task,
        {
            "mode": "backfill",
            "pipeline_run_id": run_id,
            "batch_id": batch_id,
            "source": req.source,
            "start_date": req.start_date.isoformat(),
            "end_date": req.end_date.isoformat(),
            "num_records": req.num_records,
            "triggered_by_user_id": str(admin.id),
        },
    )
    await record_audit(
        session,
        action="de.pipeline.backfill",
        resource_type="pipeline_run",
        resource_id=run_id,
        outcome="succeeded",
        actor_user_id=admin.id,
        metadata={
            "batch_id": batch_id,
            "source": req.source,
            "start_date": req.start_date.isoformat(),
            "end_date": req.end_date.isoformat(),
        },
    )
    return PipelineTriggerResponse(
        pipeline_run_id=run_id,
        batch_id=batch_id,
        message="Historical backfill queued for asynchronous execution.",
    )


@router.post("/pipeline/retry/{batch_id}", response_model=PipelineTriggerResponse, status_code=status.HTTP_202_ACCEPTED)
async def retry_batch(
    batch_id: Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,64}$")],
    session: SessionDep,
    redis: RedisDep,
    admin: AdminDep,
) -> PipelineTriggerResponse:
    _ensure_de_execution_available()
    if not await de_service.batch_exists(session, batch_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Batch '{batch_id}' not found")
    await _enforce_trigger_rate_limit(redis, admin.id)

    now = datetime.now(timezone.utc)
    run_id = f"retry_{now.strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
    await de_service.record_queued_run(
        session,
        pipeline_run_id=run_id,
        batch_id=batch_id,
        user_id=admin.id,
        environment=get_settings().environment,
    )
    await asyncio.to_thread(
        _dispatch_de_task,
        {
            "mode": "retry",
            "pipeline_run_id": run_id,
            "batch_id": batch_id,
            "triggered_by_user_id": str(admin.id),
        },
    )
    await record_audit(
        session,
        action="de.pipeline.retry",
        resource_type="pipeline_run",
        resource_id=run_id,
        outcome="succeeded",
        actor_user_id=admin.id,
        metadata={"batch_id": batch_id},
    )
    return PipelineTriggerResponse(
        pipeline_run_id=run_id,
        batch_id=batch_id,
        message=f"Retry queued for batch '{batch_id}'.",
    )
