"""Backend API tests for /api/data-engineering/* (auth, RBAC, validation, async Celery, execution boundary)."""
from __future__ import annotations

import subprocess
import sys
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest

from backend import auth
from backend.database import get_session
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
from backend.main import app


class _FakePipeline:
    def __init__(self, store: dict[str, int]) -> None:
        self.store = store
        self._ops: list[tuple[str, str]] = []

    async def __aenter__(self) -> _FakePipeline:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    def incr(self, key: str) -> None:
        self._ops.append(("incr", key))

    def expire(self, key: str, _ttl: int, nx: bool = False) -> None:
        self._ops.append(("expire", key))

    async def execute(self) -> list[int]:
        res: list[int] = []
        for op, key in self._ops:
            if op == "incr":
                self.store[key] = self.store.get(key, 0) + 1
                res.append(self.store[key])
            else:
                res.append(1)
        return res


class _FakeRedis:
    def __init__(self) -> None:
        self.revoked: set[str] = set()
        self.counts: dict[str, int] = {}

    async def exists(self, key: str) -> int:
        return 1 if key in self.revoked else 0

    async def ping(self) -> bool:
        return True

    def pipeline(self, transaction: bool = False) -> _FakePipeline:
        return _FakePipeline(self.counts)


class _DummySession:
    def __init__(self, role: str = "admin", is_active: bool = True) -> None:
        self._role = role
        self._is_active = is_active

    def add(self, _obj: object) -> None:
        return None

    async def execute(self, *args: object, **kwargs: object) -> MagicMock:
        res = MagicMock()
        res.one_or_none.return_value = SimpleNamespace(role=self._role, is_active=self._is_active)
        return res

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None


@pytest.fixture()
def de_client():
    fake_redis = _FakeRedis()
    prev_redis = getattr(app.state, "redis", None)
    had_redis = hasattr(app.state, "redis")
    app.state.redis = fake_redis

    async def _override_session():
        yield _DummySession(role="admin", is_active=True)

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[auth.get_redis] = lambda: fake_redis
    yield fake_redis
    app.dependency_overrides.clear()
    if had_redis:
        app.state.redis = prev_redis
    elif hasattr(app.state, "redis"):
        delattr(app.state, "redis")


@pytest.fixture()
def de_user_client():
    fake_redis = _FakeRedis()
    prev_redis = getattr(app.state, "redis", None)
    had_redis = hasattr(app.state, "redis")
    app.state.redis = fake_redis

    async def _override_session():
        yield _DummySession(role="user", is_active=True)

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[auth.get_redis] = lambda: fake_redis
    yield fake_redis
    app.dependency_overrides.clear()
    if had_redis:
        app.state.redis = prev_redis
    elif hasattr(app.state, "redis"):
        delattr(app.state, "redis")


def _auth_headers(user_id: uuid.UUID | None = None, *, role: str = "admin") -> dict[str, str]:
    token, _ = auth.create_access_token(user_id or uuid.uuid4(), role=role)
    return {"Authorization": f"Bearer {token}"}


def test_fastapi_startup_does_not_import_pyspark() -> None:
    """PySpark must never be imported during FastAPI module import."""
    code = "import sys; import backend.main; assert 'pyspark' not in sys.modules, 'pyspark imported eagerly!'"
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout


@pytest.mark.asyncio
async def test_de_endpoints_require_authentication(de_client) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for path in (
            "/api/data-engineering/overview",
            "/api/data-engineering/pipeline-runs",
            "/api/data-engineering/data-quality",
            "/api/data-engineering/transactions/daily",
            "/api/data-engineering/transactions/monthly",
            "/api/data-engineering/category-spending",
            "/api/data-engineering/fraud-trends",
            "/api/data-engineering/warehouse-summary",
            "/api/data-engineering/health",
        ):
            r = await client.get(path)
            assert r.status_code == 401, f"Expected 401 for unauthenticated GET {path}"

        r_post = await client.post("/api/data-engineering/pipeline/run", json={"source": "synthetic", "num_records": 1000})
        assert r_post.status_code == 401


@pytest.mark.asyncio
async def test_de_endpoints_forbid_ordinary_users(de_user_client) -> None:
    """Ordinary authenticated users (role='user') must receive 403 on ALL Data Ops routes."""
    transport = httpx.ASGITransport(app=app)
    # Even if a client somehow presents role='admin' in JWT, DB role='user' is authoritative.
    headers = _auth_headers(role="user")
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for path in (
            "/api/data-engineering/overview",
            "/api/data-engineering/pipeline-runs",
            "/api/data-engineering/data-quality",
            "/api/data-engineering/transactions/daily",
            "/api/data-engineering/transactions/monthly",
            "/api/data-engineering/category-spending",
            "/api/data-engineering/fraud-trends",
            "/api/data-engineering/warehouse-summary",
            "/api/data-engineering/health",
        ):
            r = await client.get(path, headers=headers)
            assert r.status_code == 403, f"Expected 403 for ordinary user GET {path}, got {r.status_code}"

        assert (
            await client.post("/api/data-engineering/pipeline/run", json={"source": "synthetic", "num_records": 1000}, headers=headers)
        ).status_code == 403
        assert (
            await client.post(
                "/api/data-engineering/pipeline/backfill",
                json={"source": "synthetic", "start_date": "2026-11-01", "end_date": "2026-11-15", "num_records": 1000},
                headers=headers,
            )
        ).status_code == 403
        assert (
            await client.post("/api/data-engineering/pipeline/retry/batch_1", headers=headers)
        ).status_code == 403


@pytest.mark.asyncio
async def test_de_revoked_token_is_rejected(de_client) -> None:
    uid = uuid.uuid4()
    token, _ = auth.create_access_token(uid, role="admin")
    cu = auth.decode_access_token(token)
    de_client.revoked.add(f"bl:{cu.jti}")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/data-engineering/overview", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401


@pytest.mark.asyncio
async def test_de_get_endpoints_return_expected_schemas(de_client) -> None:
    now = datetime.now(timezone.utc)
    sample_run = PipelineRunOut(
        pipeline_run_id="run_1",
        batch_id="batch_1",
        pipeline_name="FinMind_Transaction_ETL",
        execution_status="COMPLETED",
        start_time=now,
        end_time=now,
        records_extracted=100500,
        records_processed=100000,
        records_rejected=499,
        records_written=99501,
        execution_duration=120.5,
        execution_environment="local",
        quality_score=99.5,
    )

    transport = httpx.ASGITransport(app=app)
    with (
        patch("backend.de_service.get_overview", return_value=DEOverviewOut(has_runs=True, latest_run=sample_run, last_successful_run=sample_run, total_runs=1, total_records_processed=100000, total_valid_records=99501, total_rejected_records=499, latest_quality_score=99.5)),
        patch("backend.de_service.list_pipeline_runs", return_value=[sample_run]),
        patch("backend.de_service.get_data_quality", return_value=DataQualityOut(batch_id="batch_1", pipeline_status="COMPLETED", generated_at=now, processing_duration_seconds=12.0, total_records=100500, valid_records=99501, rejected_records=499, duplicate_records=500, missing_value_counts={"transaction_id": 100}, rule_failure_counts={"INVALID_AMOUNT": 99}, quality_score=99.5, quality_score_formula="(valid_records / max(deduplicated_records, 1)) * 100.0")),
        patch("backend.de_service.get_daily_transactions", return_value=[DailyTransactionMetricOut(full_date=now.date(), transaction_count=100, total_expense=5000.0, total_income=10000.0, total_refunds=200.0, flagged_count=2, avg_fraud_score=14.2)]),
        patch("backend.de_service.get_monthly_transactions", return_value=[MonthlyTransactionMetricOut(year_month="2026-12", transaction_count=100, active_users=25, total_expense=5000.0, total_income=10000.0, flagged_count=2, avg_fraud_score=14.2)]),
        patch("backend.de_service.get_category_spending", return_value=[CategorySpendingOut(category_name="Food", transaction_count=50, net_amount=2500.0, avg_amount=50.0, flagged_count=1, share_pct=50.0)]),
        patch("backend.de_service.get_fraud_trends", return_value=[FraudTrendOut(full_date=now.date(), risk_level="HIGH", transaction_count=2, flagged_count=2, flagged_amount=1500.0, avg_fraud_score=72.0)]),
        patch("backend.de_service.get_warehouse_summary", return_value=WarehouseSummaryOut(backend="postgresql", total_fact_rows=99501, dim_users=500, dim_dates=91, dim_categories=10, dim_merchants=44)),
        patch("backend.de_service.check_de_health", return_value=DEHealthOut(status="healthy", postgres_dw_ready=True, redis_ready=True, azure_configured=False)),
    ):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            headers = _auth_headers()
            assert (await client.get("/api/data-engineering/overview", headers=headers)).json()["total_valid_records"] == 99501
            assert len((await client.get("/api/data-engineering/pipeline-runs", headers=headers)).json()) == 1
            assert (await client.get("/api/data-engineering/data-quality", headers=headers)).json()["quality_score"] == 99.5
            assert len((await client.get("/api/data-engineering/transactions/daily", headers=headers)).json()) == 1
            assert len((await client.get("/api/data-engineering/transactions/monthly", headers=headers)).json()) == 1
            assert (await client.get("/api/data-engineering/category-spending", headers=headers)).json()[0]["category_name"] == "Food"
            assert (await client.get("/api/data-engineering/fraud-trends", headers=headers)).json()[0]["risk_level"] == "HIGH"
            assert (await client.get("/api/data-engineering/warehouse-summary", headers=headers)).json()["total_fact_rows"] == 99501
            assert (await client.get("/api/data-engineering/health", headers=headers)).json()["status"] == "healthy"


@pytest.mark.asyncio
async def test_de_validation_and_error_handling(de_client) -> None:
    transport = httpx.ASGITransport(app=app)
    headers = _auth_headers()
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r_dates = await client.get(
            "/api/data-engineering/transactions/daily?start_date=2026-12-10&end_date=2026-12-01",
            headers=headers,
        )
        assert r_dates.status_code == 422

        with patch("backend.de_service.get_data_quality", return_value=None):
            r_qual = await client.get("/api/data-engineering/data-quality?batch_id=missing_batch", headers=headers)
            assert r_qual.status_code == 404

        with (
            patch("backend.de_router._ensure_de_execution_available", return_value=None),
            patch("backend.de_service.batch_exists", return_value=False),
        ):
            r_retry = await client.post("/api/data-engineering/pipeline/retry/missing_batch", headers=headers)
            assert r_retry.status_code == 404


@pytest.mark.asyncio
async def test_de_pipeline_triggers_dispatch_celery_and_rate_limit(de_client) -> None:
    transport = httpx.ASGITransport(app=app)
    headers = _auth_headers()

    with (
        patch("backend.de_router._ensure_de_execution_available", return_value=None),
        patch("backend.de_service.record_queued_run", return_value=None),
        patch("backend.de_service.batch_exists", return_value=True),
        patch("backend.de_router.celery_app.send_task") as mock_send,
    ):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r_run = await client.post(
                "/api/data-engineering/pipeline/run",
                json={"source": "synthetic", "num_records": 5000},
                headers=headers,
            )
            assert r_run.status_code == 202
            assert r_run.json()["status"] == "queued"

            r_bf = await client.post(
                "/api/data-engineering/pipeline/backfill",
                json={"source": "synthetic", "start_date": "2026-11-01", "end_date": "2026-11-15", "num_records": 5000},
                headers=headers,
            )
            assert r_bf.status_code == 202

            r_retry = await client.post("/api/data-engineering/pipeline/retry/batch_1", headers=headers)
            assert r_retry.status_code == 202

            assert mock_send.call_count == 3
            assert mock_send.call_args_list[0].args[0] == "finmind.run_de_pipeline"

            # Exhaust remaining 2 of 5 triggers in 5m window, then verify 429
            assert (await client.post("/api/data-engineering/pipeline/run", json={"source": "synthetic", "num_records": 500}, headers=headers)).status_code == 202
            assert (await client.post("/api/data-engineering/pipeline/run", json={"source": "synthetic", "num_records": 500}, headers=headers)).status_code == 202
            r_rl = await client.post("/api/data-engineering/pipeline/run", json={"source": "synthetic", "num_records": 500}, headers=headers)
            assert r_rl.status_code == 429


def test_de_celery_task_tracks_failures_and_redacts_secrets() -> None:
    """Verify run_de_pipeline records RUNNING -> FAILED and scrubs sensitive substrings."""
    from backend.tasks import run_de_pipeline

    status_calls: list[dict] = []

    async def _fake_update(run_id: str, **kwargs: object) -> None:
        status_calls.append({"run_id": run_id, **kwargs})

    import sys

    fake_pipeline_mod = SimpleNamespace(
        FinMindETLPipeline=type(
            "_FakePipeline",
            (),
            {
                "__init__": lambda self, *a, **kw: None,
                "run": lambda self, *a, **kw: (_ for _ in ()).throw(
                    RuntimeError("simulated spark failure postgresql://user:supersecret@db:5432/finmind")
                ),
            },
        )
    )
    fake_settings = SimpleNamespace(de_execution_enabled=True)
    with (
        patch("backend.tasks.get_settings", return_value=fake_settings),
        patch("backend.tasks._update_de_run_status", side_effect=_fake_update),
        patch.dict(sys.modules, {"data_engineering.orchestration.pipeline": fake_pipeline_mod}),
    ):
        with pytest.raises(RuntimeError, match="simulated spark failure"):
            run_de_pipeline({"pipeline_run_id": "run_fail_1", "batch_id": "batch_fail_1", "mode": "run"})

    assert len(status_calls) == 2
    assert status_calls[0]["status"] == "RUNNING"
    assert status_calls[1]["status"] == "FAILED"
    assert "simulated spark failure" in str(status_calls[1]["error_message"])
    assert "supersecret" not in str(status_calls[1]["error_message"])
