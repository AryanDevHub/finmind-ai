# FinMind AI — Pipeline Operations Runbook (Phase 7)

> Last updated: **2026-12-31** · Lifecycle: [`job_lifecycle.py`](../data_engineering/orchestration/job_lifecycle.py)

## 1. Finite State Machine

`CREATED → QUEUED → RUNNING → {SUCCEEDED, FAILED, CANCELLATION_REQUESTED, RETRY_SCHEDULED}`
- Illegal transitions (e.g. `CREATED → SUCCEEDED`) raise `ValueError`.
- `is_stale(max_silence_seconds=300)` flags hung `RUNNING` jobs based on `last_heartbeat_at`.
- `make_idempotency_key()` generates deterministic SHA-256 keys (`de_idem_*`) to prevent duplicate dispatch.

## 2. Failure & Recovery Boundaries

| Failure Point | Recovery Behavior |
|---|---|
| Before extraction | Job marked `FAILED`; watermark untouched; safe to retry |
| During Bronze/Silver/Gold | Prior watermark untouched; rerun batch idempotently |
| During warehouse load | SQLite/PG transaction rolls back atomically; no partial fact commit |
| After warehouse commit, before metadata update | Re-running upsert on `source_transaction_id` is idempotent |
| Historical backfill / replay | Monotonic `advance_watermark()` ignores older `(timestamp, id)` cursors |

## 3. Enabling `DE_EXECUTION_ENABLED`

Keep `DE_EXECUTION_ENABLED=false` until:
1. `de_worker` container builds with Celery/Redis + `backend/` minimal deps and responds to `inspect ping`.
2. Live PostgreSQL/Redis integration executes `POST /api/data-engineering/pipeline/run` → `de_worker` → warehouse commit → metadata `COMPLETED`.
