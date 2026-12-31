# ADR-0008: Data Engineering Execution Boundary & Warehouse Reliability

- **Status:** Accepted
- **Date:** 2026-12-31
- **Phase:** 7 — Enterprise Data Engineering, Warehouse Reliability & Pipeline Operations

## Context
The Phase 7 audit confirmed four concrete defects in the existing Data Engineering subsystem:
1. `backend/celery_app.py` had no `task_routes`, so `finmind.run_de_pipeline` was dispatched to the default `celery` queue consumed by the lean `celery_worker` container (which excludes `data_engineering`, Java, and PySpark).
2. `docker-compose.yml` lacked a dedicated `de_worker` queue consumer service listening on `-Q data_engineering`.
3. `data_engineering/warehouse/loaders.py` stored `transaction_amount` as SQLite `REAL` without exact minor-unit paise, and leaked SQLite file handles on Windows (`with conn:` commits without closing).
4. `data_engineering/ingestion/postgres_extractor.py` cast `amount::float8` and filtered on event-time `occurred_at` rather than arrival time (`created_at`).

## Decisions
1. **Dedicated Celery queue isolation:** Route `finmind.run_de_pipeline` exclusively to queue `data_engineering`; constrain lean `celery_worker` to `-Q celery`; add `de_worker` under `profiles: ["data-engineering"]`. Keep `DE_EXECUTION_ENABLED=false` until the container image includes the required Celery worker runtime and passes live Docker/PG/Redis integration tests.
2. **No Kafka / Airflow / Kubernetes / dbt / Delta bloat:** Retain PySpark + Parquet + Celery + Redis + PostgreSQL/SQLite.
3. **Exact minor-unit paise (`amount_paise INTEGER`):** Convert monetary amounts with `Decimal` (`to_paise()`) and enforce exact row accounting + paise reconciliation before declaring a batch healthy.
4. **Monotonic compound watermarks:** Include `created_at` arrival-time extraction option (`use_arrival_time=True`) and reject watermark regression on replay/backfill.
5. **Versioned data contracts & OpenLineage-compatible JSONL:** Explicitly reject breaking schema changes, preserve additive columns with warning, and emit PII-free lineage events.

## Rejected Alternatives
- **Mounting Docker socket into the FastAPI container:** Rejected (severe container-escape security risk).
- **Installing PySpark/JVM into `Dockerfile.backend`:** Rejected (bloats API image by GBs and risks memory contention on request hot paths).
- **Adding Airflow/Kafka/dbt:** Rejected (unnecessary operational complexity for current scale).
