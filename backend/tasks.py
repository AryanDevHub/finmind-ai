
from __future__ import annotations

import asyncio
import bisect
import json
import logging
import statistics
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
import redis as redis_sync
from sqlalchemy import delete, func, null, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend import analytics, embeddings
from backend.alerts import alert_payload, factor_label, publish_alert_sync
from backend.celery_app import celery_app
from backend.database import BankConnection, Budget, RefreshToken, Transaction, create_task_engine, spent_subquery
from backend.logging_util import redact_sensitive
from backend.settings import get_settings
from backend.timeutil import month_bounds, month_key
from backend.velocity import NEUTRAL
from ml_models.scorer import FraudScorer

log = logging.getLogger(__name__)
_RETRY = {"autoretry_for": (Exception,), "retry_backoff": True, "retry_backoff_max": 300, "max_retries": 5}

_scorer: FraudScorer | None = None


def _get_scorer() -> FraudScorer:
    """Load the ONNX model once per worker process, not once per task."""
    global _scorer
    if _scorer is None:
        s = get_settings()
        _scorer = FraudScorer(s.model_dir, strict=s.environment == "prod")
    return _scorer


@asynccontextmanager
async def _session() -> AsyncIterator[AsyncSession]:
    """One NullPool engine per task run: each asyncio.run() has its own loop, so pools can't be shared."""
    engine = create_task_engine()
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as s:
            try:
                yield s
                await s.commit()
            except BaseException:
                await s.rollback()
                raise
    finally:
        await engine.dispose()


# ───────────────────────────── Embeddings ────────────────────────────────
async def _embed_ids(ids: list[uuid.UUID] | None, limit: int = 200) -> int:
    async with _session() as s:
        q = select(Transaction).where(Transaction.embedding.is_(None))
        if ids is not None:
            q = q.where(Transaction.id.in_(ids))
        else:  # reconciliation: skip rows younger than 10 s, their own event is still in flight
            q = q.where(Transaction.created_at < func.now() - text("interval '10 seconds'"))
        rows = (await s.execute(q.order_by(Transaction.created_at).limit(limit))).scalars().all()
        if not rows:
            return 0
        vecs = embeddings.embed_texts([embeddings.transaction_text(r.description, r.merchant, r.category) for r in rows])
        now = datetime.now(timezone.utc)
        await s.execute(update(Transaction), [{"id": r.id, "embedding": v, "embedded_at": now} for r, v in zip(rows, vecs)])
        return len(rows)


@celery_app.task(name="finmind.embed_transaction", **_RETRY)
def embed_transaction(tx_id: str) -> int:
    return asyncio.run(_embed_ids([uuid.UUID(tx_id)]))


@celery_app.task(name="finmind.embed_pending", **_RETRY)
def embed_pending() -> int:
    n = asyncio.run(_embed_ids(None))
    if n:
        log.info("embedded %d pending transactions", n)
    return n


# ───────────────────────────── Budgets ───────────────────────────────────
async def _refresh_budget(user_id: uuid.UUID, category: str, month: str) -> None:
    start, end = month_bounds(month)
    async with _session() as s:
        await s.execute(
            update(Budget)
            .where(Budget.user_id == user_id, Budget.category == category, Budget.month == month)
            .values(spent_amount=spent_subquery(start, end))
        )


@celery_app.task(name="finmind.refresh_budget_spent", **_RETRY)
def refresh_budget_spent(user_id: str, category: str, month: str) -> None:
    asyncio.run(_refresh_budget(uuid.UUID(user_id), category, month))


async def _reconcile_budgets() -> None:
    month = month_key(datetime.now(timezone.utc))
    start, end = month_bounds(month)
    async with _session() as s:
        await s.execute(update(Budget).where(Budget.month == month).values(spent_amount=spent_subquery(start, end)))


@celery_app.task(name="finmind.reconcile_budgets", **_RETRY)
def reconcile_budgets() -> None:
    asyncio.run(_reconcile_budgets())


# ───────────────────────────── Bank Sync (AA) ────────────────────────────
def _categorize_narration(narration: str) -> str:
    """Simple keyword-based categorization for bank narrations."""
    n = narration.lower()
    mapping = {
        "Food": ["swiggy", "zomato", "restaurant", "food", "cafe", "pizza", "burger", "kitchen", "dhaba", "biryani", "bakery"],
        "Transport": ["uber", "ola", "rapido", "metro", "irctc", "railway", "petrol", "diesel", "fuel", "parking", "toll"],
        "Shopping": ["amazon", "flipkart", "myntra", "ajio", "mall", "mart", "store", "shop", "meesho"],
        "Entertainment": ["netflix", "hotstar", "prime", "spotify", "cinema", "movie", "game", "bookmyshow"],
        "Bills": ["electricity", "water", "gas", "internet", "broadband", "mobile", "recharge", "postpaid", "emi", "insurance", "rent"],
        "Health": ["pharmacy", "hospital", "clinic", "doctor", "medical", "medicine", "apollo", "medplus", "1mg"],
        "Education": ["school", "college", "university", "course", "udemy", "coursera", "tuition", "books"],
        "Salary": ["salary", "payroll"],
        "Investment": ["mutual fund", "zerodha", "groww", "sip", "stock", "invest", "fd", "fixed deposit", "ppf", "nps"],
    }
    for cat, keywords in mapping.items():
        if any(kw in n for kw in keywords):
            return cat
    return "Other"


def _batch_velocity(parsed: list[dict[str, Any]]) -> None:
    """
    Fill tx_count_5m / tx_sum_24h / amount_to_avg_ratio for every EXPENSE in the batch, from the batch's own
    earlier expenses (same definitions as training: prior events only, ratio = amount / median of previous <=50,
    1.0 when fewer than 3 prior). Mutates `parsed` in place. Does not look at older rows already in the DB.
    """
    exp = sorted((p for p in parsed if p["tx_type"] == "expense"), key=lambda p: p["occurred"])
    ts = [p["occurred"].timestamp() for p in exp]
    amts = [float(p["amount"]) for p in exp]
    prefix = [0.0]
    for a in amts:
        prefix.append(prefix[-1] + a)
    for i, p in enumerate(exp):
        j5 = bisect.bisect_right(ts, ts[i] - 300.0, 0, i)
        j24 = bisect.bisect_right(ts, ts[i] - 86_400.0, 0, i)
        prior = amts[max(0, i - 50):i]
        med = statistics.median(prior) if len(prior) >= 3 else 0.0
        p["velocity"] = {
            "tx_count_5m": float(i - j5),
            "tx_sum_24h": prefix[i] - prefix[j24],
            "amount_to_avg_ratio": amts[i] / med if med > 0 else 1.0,
        }


async def _process_aa_data_session(session_id: str, user_id: uuid.UUID, connection_id: uuid.UUID) -> int:
    """Fetch bank statement data, sanitize, deduplicate, categorize, score, persist, and alert on fresh flagged rows."""
    from backend.aa_client import (AAGatewayClient, classify_transaction_type, compute_dedup_hash,
                                   extract_merchant_name, sanitize_narration)

    settings = get_settings()
    if not settings.aa_api_key:
        log.error("AA API key not configured")
        return 0

    client = AAGatewayClient(
        base_url=settings.aa_base_url, api_key=settings.aa_api_key,
        api_secret=settings.aa_api_secret or "", webhook_secret=settings.aa_webhook_secret or "",
    )
    try:
        raw_transactions = await client.fetch_financial_data(session_id)
    finally:
        await client.close()

    # 1) parse + normalise (bad rows are skipped, never fatal: the DB has CHECK (amount > 0))
    parsed: list[dict[str, Any]] = []
    for raw in raw_transactions:
        try:
            signed = Decimal(str(raw.get("amount", 0)))
        except InvalidOperation:
            continue
        amount = abs(signed)
        if amount <= 0:
            continue
        ts = str(raw.get("transactionTimestamp") or "")
        try:
            occurred = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            occurred = datetime.now(timezone.utc)
        if occurred.tzinfo is None:
            occurred = occurred.replace(tzinfo=timezone.utc)
        narration_raw = raw.get("narration", "") or ""
        narration = sanitize_narration(narration_raw)
        parsed.append({
            "amount": amount, "occurred": occurred, "ts": ts,
            "narration": narration, "merchant": extract_merchant_name(narration_raw),
            "tx_type": classify_transaction_type(raw.get("type", "DEBIT")),
            "category": _categorize_narration(narration),
            "dedup": compute_dedup_hash(user_id, raw.get("txnId", ""), signed, ts),
            "velocity": NEUTRAL.as_kwargs(),
        })

    # 2) velocity features from the batch itself, so card-testing patterns in bank data are visible
    _batch_velocity(parsed)

    # 3) score expenses
    scorer = _get_scorer()
    items: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for p in parsed:
        score_pct, level, flagged, version = 0.0, "LOW", False, None
        factors: list[dict[str, Any]] = []
        if p["tx_type"] == "expense":
            local = p["occurred"].astimezone(settings.tz)  # the model was trained on LOCAL hour, not UTC
            res = scorer.score(amount=float(p["amount"]), category=p["category"], hour=local.hour,
                               day_of_week=local.weekday(), **p["velocity"])
            score_pct, level, flagged, version = res.score_pct, res.risk_level, res.is_flagged, res.model_version
            factors = [{"feature": f.feature, "label": factor_label(f.feature, f.value), "value": f.value,
                        "contribution": f.contribution, "direction": f.direction} for f in res.factors]
        row = dict(
            id=uuid.uuid4(), user_id=user_id, description=p["narration"][:200] or "Bank transaction",
            merchant=p["merchant"][:120] if p["merchant"] else None, amount=p["amount"], category=p["category"],
            transaction_type=p["tx_type"], occurred_at=p["occurred"], fraud_score=score_pct, risk_level=level,
            is_flagged=flagged, fraud_factors=factors or null(), model_version=version,
            bank_txn_hash=p["dedup"], source="bank_sync",
        )
        items.append((row, factors))

    # 4) persist: ON CONFLICT DO NOTHING on bank_txn_hash replaces the old N+1 SELECT dedup and is race-free
    inserted: set[str] = set()
    async with _session() as s:
        for i in range(0, len(items), 500):
            chunk = [r for r, _ in items[i:i + 500]]
            if not chunk:
                continue
            res = await s.execute(
                pg_insert(Transaction).values(chunk)
                .on_conflict_do_nothing(index_elements=["bank_txn_hash"])
                .returning(Transaction.bank_txn_hash)
            )
            inserted.update(res.scalars().all())
        await s.execute(
            update(BankConnection).where(BankConnection.id == connection_id)
            .values(last_synced_at=datetime.now(timezone.utc))
        )

    new_items = [(r, f) for r, f in items if r["bank_txn_hash"] in inserted]

    # 5) follow-up jobs: budgets (never refreshed after sync before) + embeddings
    touched = {(r["category"], month_key(r["occurred_at"])) for r, _ in new_items if r["transaction_type"] == "expense"}
    for cat, month in touched:
        celery_app.send_task("finmind.refresh_budget_spent", args=[str(user_id), cat, month])
    if new_items:
        celery_app.send_task("finmind.embed_pending")

    # 6) live alerts, only for FRESH flagged rows: the first sync imports ~180 days of history and must not spam
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    fresh = [(r, f) for r, f in new_items if r["is_flagged"] and r["occurred_at"] >= cutoff]
    if fresh:
        rc = redis_sync.Redis.from_url(settings.redis_url, decode_responses=True)
        try:
            for r, f in fresh:
                publish_alert_sync(rc, user_id, alert_payload(
                    tx_id=r["id"], description=r["description"], amount=r["amount"], category=r["category"],
                    risk_level=r["risk_level"], fraud_score=r["fraud_score"], factors=f,
                    source="bank_sync", occurred_at=r["occurred_at"]))
        finally:
            rc.close()

    log.info("Bank sync: inserted %d transactions for user %s", len(new_items), user_id)
    return len(new_items)


@celery_app.task(name="finmind.process_aa_data_session", **_RETRY)
def process_aa_data_session(session_id: str, user_id: str, connection_id: str) -> int:
    return asyncio.run(_process_aa_data_session(session_id, uuid.UUID(user_id), uuid.UUID(connection_id)))


# ───────────────────────────── Anomalies ─────────────────────────────────
async def _score_user_anomalies(user_id: uuid.UUID) -> int:
    tz = get_settings().tz
    async with _session() as s:
        rows = (
            await s.execute(
                select(Transaction.id, Transaction.amount, Transaction.category, Transaction.occurred_at)
                .where(Transaction.user_id == user_id, Transaction.transaction_type == "expense")
            )
        ).all()
        df = pd.DataFrame(rows, columns=["id", "amount", "category", "occurred_at"])
        if df.empty:
            return 0
        df["amount"] = df["amount"].astype(float)
        df["occurred_at"] = pd.to_datetime(df["occurred_at"], utc=True).dt.tz_convert(tz)
        results = analytics.score_anomalies(df)
        if results is None:
            return 0
        now = datetime.now(timezone.utc)
        await s.execute(update(Transaction), [
            {"id": r.tx_id, "anomaly_score": r.score, "is_anomaly": r.is_anomaly,
             "anomaly_method": r.method, "anomaly_scored_at": now} for r in results
        ])
        return sum(r.is_anomaly for r in results)


@celery_app.task(name="finmind.score_user_anomalies", **_RETRY)
def score_user_anomalies(user_id: str) -> int:
    return asyncio.run(_score_user_anomalies(uuid.UUID(user_id)))


async def _active_user_ids() -> list[str]:
    async with _session() as s:
        q = select(Transaction.user_id).where(Transaction.transaction_type == "expense").group_by(Transaction.user_id)
        return [str(u) for u in (await s.execute(q)).scalars().all()]


@celery_app.task(name="finmind.nightly_anomalies")
def nightly_anomalies() -> int:
    ids = asyncio.run(_active_user_ids())
    for uid in ids:
        score_user_anomalies.delay(uid)
    return len(ids)


# ───────────────────────────── Forecasts ─────────────────────────────────
async def _forecast_user(user_id: uuid.UUID) -> dict:
    tz_name = get_settings().app_timezone
    async with _session() as s:
        rows = (
            await s.execute(
                text(
                    "SELECT date_trunc('week', timezone(:tz, occurred_at))::date AS wk, SUM(amount) AS total "
                    "FROM transactions WHERE user_id = :u AND transaction_type = 'expense' GROUP BY 1 ORDER BY 1"
                ),
                {"tz": tz_name, "u": user_id},
            )
        ).all()
    now_local = datetime.now(timezone.utc).astimezone(get_settings().tz)
    this_week = (now_local - timedelta(days=now_local.weekday())).date()
    weekly = pd.Series({pd.Timestamp(r.wk): float(r.total) for r in rows if r.wk < this_week}, dtype=float)  # complete weeks only
    if weekly.empty or len(weekly) < analytics.MIN_FORECAST_WEEKS:
        return {"status": "insufficient_data", "history_weeks": int(len(weekly)),
                "min_required_weeks": analytics.MIN_FORECAST_WEEKS}
    weekly = weekly.reindex(pd.date_range(weekly.index.min(), weekly.index.max(), freq="W-MON"), fill_value=0.0)
    result = analytics.forecast_weekly(weekly)
    return {"status": "ok", **(result or {})}


@celery_app.task(name="finmind.forecast_user", **_RETRY)
def forecast_user(user_id: str) -> str:
    payload = asyncio.run(_forecast_user(uuid.UUID(user_id)))
    payload["computed_at"] = datetime.now(timezone.utc).isoformat()
    r = redis_sync.Redis.from_url(get_settings().redis_url, decode_responses=True)
    try:
        r.set(f"forecast:{user_id}", json.dumps(payload), ex=36 * 3600)
    finally:
        r.close()
    return payload["status"]


@celery_app.task(name="finmind.nightly_forecasts")
def nightly_forecasts() -> int:
    ids = asyncio.run(_active_user_ids())
    for uid in ids:
        forecast_user.delay(uid)
    return len(ids)


# ───────────────────────────── Housekeeping ──────────────────────────────
async def _purge_tokens() -> int:
    async with _session() as s:
        res = await s.execute(delete(RefreshToken).where(RefreshToken.expires_at < datetime.now(timezone.utc) - timedelta(days=1)))
        return res.rowcount or 0


@celery_app.task(name="finmind.purge_refresh_tokens")
def purge_refresh_tokens() -> int:
    return asyncio.run(_purge_tokens())


# ───────────────────────────── Data Engineering ETL ──────────────────────
async def _update_de_run_status(
    pipeline_run_id: str,
    *,
    status: str,
    end_time: datetime | None = None,
    records_extracted: int = 0,
    records_processed: int = 0,
    records_rejected: int = 0,
    records_written: int = 0,
    execution_duration: float = 0.0,
    quality_score: float | None = None,
    error_message: str | None = None,
) -> None:
    async with _session() as s:
        await s.execute(
            text("""
                UPDATE analytics_meta.pipeline_runs
                SET execution_status = :status,
                    end_time = :end_time,
                    records_extracted = :extracted,
                    records_processed = :processed,
                    records_rejected = :rejected,
                    records_written = :written,
                    execution_duration = :duration,
                    quality_score = :qscore,
                    error_message = :err
                WHERE pipeline_run_id = :run_id
            """),
            {
                "status": status,
                "end_time": end_time,
                "extracted": records_extracted,
                "processed": records_processed,
                "rejected": records_rejected,
                "written": records_written,
                "duration": execution_duration,
                "qscore": quality_score,
                "err": error_message,
                "run_id": pipeline_run_id,
            },
        )


@celery_app.task(name="finmind.run_de_pipeline", **_RETRY)
def run_de_pipeline(payload: dict[str, Any]) -> dict[str, Any]:
    """Execute the Data Engineering Medallion pipeline lazily inside a DE-enabled worker only."""
    import importlib.util

    run_id = str(payload["pipeline_run_id"])
    batch_id = str(payload["batch_id"])
    mode = payload.get("mode", "run")

    s = get_settings()
    if not s.de_execution_enabled or importlib.util.find_spec("data_engineering") is None:
        msg = "Data engineering runtime is not enabled or installed in this worker."
        asyncio.run(
            _update_de_run_status(
                run_id,
                status="FAILED",
                end_time=datetime.now(timezone.utc),
                error_message=msg,
            )
        )
        return {"pipeline_run_id": run_id, "batch_id": batch_id, "status": "FAILED", "reason": msg}

    from data_engineering.config.settings import get_de_config
    from data_engineering.orchestration.pipeline import FinMindETLPipeline

    asyncio.run(_update_de_run_status(run_id, status="RUNNING"))
    try:
        cfg = get_de_config("local")
        pipeline = FinMindETLPipeline(config=cfg)
        if mode == "retry":
            res = pipeline.rerun_bronze_batch(batch_id)
        elif mode == "backfill":
            start_dt = datetime.fromisoformat(payload["start_date"]).replace(tzinfo=timezone.utc)
            end_dt = datetime.fromisoformat(payload["end_date"]).replace(tzinfo=timezone.utc)
            res = pipeline.run(
                source=payload.get("source", "synthetic"),
                num_records=int(payload.get("num_records", 25_000)),
                backfill_start=start_dt,
                backfill_end=end_dt,
                batch_id=batch_id,
                advance_watermark=False,
            )
        else:
            res = pipeline.run(
                source=payload.get("source", "synthetic"),
                num_records=int(payload.get("num_records", 10_000)),
                batch_id=batch_id,
            )

        asyncio.run(
            _update_de_run_status(
                run_id,
                status="COMPLETED",
                end_time=res.run_record.end_time,
                records_extracted=res.run_record.records_extracted,
                records_processed=res.run_record.records_processed,
                records_rejected=res.run_record.records_rejected,
                records_written=res.run_record.records_written,
                execution_duration=res.run_record.execution_duration,
                quality_score=res.quality_report.quality_score,
            )
        )
        return {"pipeline_run_id": run_id, "batch_id": batch_id, "status": "COMPLETED"}
    except Exception as exc:
        log.exception("DE pipeline failed for run_id=%s batch_id=%s", run_id, batch_id)
        safe_err = redact_sensitive(str(exc))[:300]
        asyncio.run(
            _update_de_run_status(
                run_id,
                status="FAILED",
                end_time=datetime.now(timezone.utc),
                error_message=safe_err,
            )
        )
        raise


# ───────────────────── Phase 2: Document Intelligence ────────────────────
@celery_app.task(name="finmind.process_document", **_RETRY)
def process_document(document_id: str, user_id: str, job_id: str | None = None) -> dict[str, Any]:
    """Asynchronously decrypt, parse, classify, extract, chunk, and reconcile a financial document."""
    from backend.documents.service import process_document_by_id

    async def _run() -> dict[str, Any]:
        async with _session() as s:
            doc = await process_document_by_id(
                s,
                document_id=uuid.UUID(document_id),
                user_id=uuid.UUID(user_id),
                job_id=uuid.UUID(job_id) if job_id else None,
                embed_fn=embeddings.embed_texts,
            )
            return {
                "document_id": str(doc.id),
                "status": doc.status,
                "doc_type": doc.doc_type,
                "ocr_status": doc.ocr_status,
            }

    return asyncio.run(_run())


# ───────────────────── Phase 5: Proactive Insights ───────────────────────
@celery_app.task(name="finmind.refresh_proactive_insights", **_RETRY)
def refresh_proactive_insights(user_id: str, period_label: str | None = None) -> dict[str, Any]:
    """Idempotently recompute deterministic proactive financial insights for one tenant.

    Note: Requires live PostgreSQL & Celery worker execution to be runtime-verified.
    """
    from datetime import date as _date

    from backend.database import FinancialInsight
    from backend.financial.planning.cashflow import compute_financial_position
    from backend.financial.planning.emergency_fund import compute_emergency_reserve
    from backend.financial.planning.insights import generate_proactive_insights
    from backend.financial.planning.recurring import detect_recurring_patterns

    uid = uuid.UUID(user_id)

    async def _run() -> dict[str, Any]:
        async with _session() as s:
            txs = (
                await s.execute(select(Transaction).where(Transaction.user_id == uid).order_by(Transaction.occurred_at.desc()).limit(500))
            ).scalars().all()
            tx_dicts = [
                {"id": str(t.id), "description": t.description, "merchant": t.merchant, "category": t.category, "amount": str(t.amount), "transaction_type": t.transaction_type, "occurred_at": t.occurred_at.isoformat()}
                for t in txs
            ]
            today = _date.today()
            month = period_label or today.strftime("%Y-%m")
            pos = compute_financial_position(transactions=tx_dicts, as_of_date=today, month_prefix=month)
            res = compute_emergency_reserve(liquid_cash_reserve=None, monthly_essential_expense=pos.monthly_essential_expense.value)
            pats = detect_recurring_patterns(tx_dicts, as_of_date=today)
            existing_rows = (
                await s.execute(select(FinancialInsight).where(FinancialInsight.user_id == uid))
            ).scalars().all()
            existing_fps = {r.fingerprint: (r.resolution_status, r.detected_at) for r in existing_rows}
            items = generate_proactive_insights(
                position=pos, emergency_reserve=res, recurring_patterns=pats,
                transactions=tx_dicts, period_label=month, existing_fingerprints=existing_fps,
            )
            inserted = 0
            for it in items:
                if it.fingerprint in existing_fps:
                    continue
                s.add(
                    FinancialInsight(
                        user_id=uid, fingerprint=it.fingerprint, event_type=it.event_type,
                        severity=it.severity, period_label=it.period_label,
                        impact_amount=it.impact_amount, title=it.title,
                        explanation=it.explanation, suggested_action=it.suggested_action,
                        evidence_ids_json=it.evidence_ids, resolution_status="open",
                    )
                )
                inserted += 1
            return {"user_id": user_id, "period": month, "generated": len(items), "inserted": inserted}

    return asyncio.run(_run())