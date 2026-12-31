# FinMind AI — Proactive Financial Intelligence (Phase 5)

> Last updated: **2026-12-31** · Source: [`backend/financial/planning/insights.py`](../backend/financial/planning/insights.py)

## 1. Deterministic Event Rules (No Continuous Background LLM)

| Event Type | Trigger | Default Severity |
|---|---|---|
| `cashflow_deficit` | Expenses exceed income in period | `high` |
| `budget_overrun` | Live spent > budget limit | `warning` / `high` (`>=25%` over) |
| `insufficient_emergency_reserve` | Runway `< 3` months (`low`) or `< 1` month (`critical`) | `warning` / `high` |
| `recurring_charge_increase` | Latest recurring charge `>= 10%` above prior average | `warning` |
| `goal_behind_schedule` | Planned monthly funding below required monthly funding | `warning` |
| `tds_or_doc_conflict` | Open Phase 2 reconciliation finding | `warning` / `high` |
| `duplicate_transaction` | Same date + merchant + exact amount (excl. transfers/refunds) | `warning` |
| `missing_liquid_reserve` | Cash reserve unknown | `info` |

## 2. Deduplication & Alert-Fatigue Controls

- **Stable SHA-256 fingerprints:** `ins_<sha256(event_type:scope:period)[:16]>`.
- **Cooldown suppression:** Identical `open`, `snoozed`, or `dismissed` events suppressed within `cooldown_hours` (default `72h`).
- **Scheduled worker:** `finmind.refresh_proactive_insights` added to `backend/tasks.py` (`NullPool` per-task engine). **Status:** implemented, **not runtime-verified** locally until live PostgreSQL & Celery worker run.
