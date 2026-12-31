# FinMind AI — Data Engineering Architecture (Phase 7)

> Last updated: **2026-12-31** · Decision: [ADR-0008](DECISIONS/0008-data-engineering-execution-architecture.md)
> **Execution Gate:** `DE_EXECUTION_ENABLED=false` remains enforced by default until live Docker/PostgreSQL/Redis `de_worker` integration tests execute cleanly.

## 1. Execution Boundary & Queue Isolation

- **Lean API & worker (`Dockerfile.backend`):** `celery_worker` listens strictly on `-Q celery`. PySpark is never imported on API startup.
- **Dedicated DE routing (`backend/celery_app.py`, `backend/de_router.py`):** `finmind.run_de_pipeline` explicitly routes to queue **`data_engineering`**.
- **Dedicated DE worker (`docker-compose.yml`, `--profile data-engineering`):** `de_worker` service consumes `-Q data_engineering` with `--concurrency 1`.
- **Packaging note:** `Dockerfile.data-engineering` currently installs PySpark/Java + `data_engineering/` only; adding the Celery/Redis worker packages and verifying `de_worker` startup inside Docker remains a deployment prerequisite before setting `DE_EXECUTION_ENABLED=true`.

## 2. Core Phase 7 Modules

- `data_engineering/orchestration/job_lifecycle.py` — finite state machine (`CREATED → QUEUED → RUNNING → SUCCEEDED / FAILED / CANCELLATION_REQUESTED → CANCELLED / RETRY_SCHEDULED`), SHA-256 idempotency keys, heartbeat stale-job detection.
- `data_engineering/ingestion/watermark.py` — compound `(timestamp, id)` comparator handling identical timestamps and monotonic non-regression on replay/backfill.
- `data_engineering/ingestion/postgres_extractor.py` — `READ ONLY` extraction using `amount::text` (`Decimal` → `amount_paise`), PII (`description`) excluded, optional `use_arrival_time=True` (`created_at`) to capture late-arriving transactions.
- `data_engineering/contracts.py` — versioned `SOURCE_CONTRACT_V1` / `SILVER_CONTRACT_V1` schema-evolution checks (`compatible_identical`, `compatible_additive`, `breaking_incompatible`).
- `data_engineering/quality/reconciliation.py` — exact minor-unit (`int` paise) row accounting & source-to-warehouse reconciliation.
- `data_engineering/lineage.py` — OpenLineage v1-style JSONL events without raw PII payloads.
- `data_engineering/warehouse/loaders.py` — fixed Windows SQLite connection closing leak (`try ... finally: conn.close()`), additive `amount_paise INTEGER` column, idempotent upserts on `source_transaction_id`.

## 3. Cloud Portability Status

Azure templates (`data_engineering/azure/data_factory/`, `data_engineering/databricks/`, `storage/adls_storage.py`) are **illustrative configuration templates only** — no paid Azure infrastructure is provisioned or deployed.
