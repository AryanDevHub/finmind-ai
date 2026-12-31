"""recurring.py — Deterministic recurring transaction & subscription pattern detector.

Uses merchant normalization, direction, amount similarity, date intervals, and occurrence count.
Predicted future charges are NEVER stored or returned as completed transactions.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from backend.financial.planning.models import Cadence, RecurringPattern, RecurringStatus

_NOISE_RE = re.compile(r"\b(upi|imps|neft|pos|txn|ref|autopay|mandate|bill|order|id|\d{3,})\b", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")
_ZERO = Decimal("0")


def normalize_merchant(raw: str) -> str:
    cleaned = _NOISE_RE.sub(" ", raw.lower())
    cleaned = re.sub(r"[^a-z\s]", " ", cleaned)
    cleaned = _SPACE_RE.sub(" ", cleaned).strip()
    return cleaned[:40] or "unknown"


def _parse_date(val: Any) -> date | None:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val or "").strip()
    if len(s) >= 10:
        try:
            return date.fromisoformat(s[:10])
        except ValueError:
            return None
    return None


def _classify_cadence(intervals: list[int]) -> tuple[Cadence, int | None, Decimal]:
    if not intervals:
        return "irregular", None, Decimal("0.2")
    med = sorted(intervals)[len(intervals) // 2]
    if 6 <= med <= 8:
        return "weekly", 7, Decimal("0.85")
    if 26 <= med <= 35:
        return "monthly", 30, Decimal("0.90")
    if 80 <= med <= 100:
        return "quarterly", 91, Decimal("0.82")
    if 345 <= med <= 385:
        return "annual", 365, Decimal("0.80")
    return "irregular", None, Decimal("0.40")


def detect_recurring_patterns(
    transactions: list[dict[str, Any]],
    *,
    as_of_date: date,
    amount_variance_pct: Decimal = Decimal("0.15"),
) -> list[RecurringPattern]:
    """Detect monthly/quarterly/annual/weekly recurring expenses & income deterministically."""
    groups: dict[tuple[str, str], list[tuple[date, Decimal, str, str]]] = defaultdict(list)
    for tx in transactions:
        if tx.get("is_transfer") or tx.get("is_refund"):
            continue
        dt = _parse_date(tx.get("occurred_at") or tx.get("date"))
        if dt is None:
            continue
        raw_name = str(tx.get("merchant") or tx.get("description") or "").strip()
        if not raw_name:
            continue
        desc_low = str(tx.get("description", "")).lower()
        if "refund" in desc_low or "reversal" in desc_low:
            continue
        norm = normalize_merchant(raw_name)
        if norm == "unknown":
            continue
        direction = "income" if str(tx.get("transaction_type", "expense")).lower() == "income" else "expense"
        amt = abs(Decimal(str(tx.get("amount", 0))))
        if amt <= _ZERO:
            continue
        groups[(norm, direction)].append((dt, amt, str(tx.get("category", "Other")), str(tx.get("id", ""))))

    patterns: list[RecurringPattern] = []
    for (norm, direction), rows in groups.items():
        if len(rows) < 2:
            continue
        rows.sort(key=lambda r: r[0])
        # Deduplicate same-day duplicate charges so double-charges don't masquerade as weekly cadence
        deduped: list[tuple[date, Decimal, str, str]] = []
        for r in rows:
            if deduped and (r[0] - deduped[-1][0]).days <= 2 and abs(r[1] - deduped[-1][1]) <= Decimal("1"):
                continue
            deduped.append(r)
        if len(deduped) < 2:
            continue

        intervals = [(deduped[i][0] - deduped[i - 1][0]).days for i in range(1, len(deduped))]
        cadence, step_days, base_conf = _classify_cadence(intervals)
        if cadence == "irregular" and len(deduped) < 3:
            continue

        amounts = [r[1] for r in deduped]
        avg_amt = (sum(amounts, _ZERO) / Decimal(len(amounts))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        min_amt, max_amt = min(amounts), max(amounts)
        spread = (max_amt - min_amt) / avg_amt if avg_amt > _ZERO else _ZERO
        # Reject wild non-recurring amounts unless irregular bill with 3+ occurrences
        if spread > amount_variance_pct and cadence == "irregular":
            continue

        # Detect recent charge increase vs earlier average
        inc_pct: Decimal | None = None
        if len(amounts) >= 2:
            prev_avg = sum(amounts[:-1], _ZERO) / Decimal(len(amounts) - 1)
            if prev_avg > _ZERO and amounts[-1] > prev_avg * Decimal("1.05"):
                inc_pct = ((amounts[-1] - prev_avg) / prev_avg * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

        last_dt = deduped[-1][0]
        next_dt = last_dt + timedelta(days=step_days) if step_days else None
        is_stale = step_days is not None and (as_of_date - last_dt).days > int(step_days * 2.2)

        if is_stale:
            cls: RecurringStatus = "discontinued"
        elif direction == "income":
            cls = "recurring_income"
        elif cadence == "irregular":
            cls = "irregular"
        elif spread > amount_variance_pct:
            cls = "uncertain"
        elif len(deduped) >= 3 and step_days == 30 and avg_amt <= Decimal("5000"):
            cls = "potential_subscription"
        else:
            cls = "inferred"

        pid = "rec_" + hashlib.sha256(f"{norm}:{direction}:{cadence}".encode()).hexdigest()[:12]
        patterns.append(
            RecurringPattern(
                pattern_id=pid,
                merchant_normalized=norm,
                direction=direction,  # type: ignore[arg-type]
                cadence=cadence,
                average_amount=avg_amt,
                min_amount=min_amt,
                max_amount=max_amt,
                occurrence_count=len(deduped),
                last_seen_date=last_dt,
                next_expected_date=next_dt,
                category=deduped[-1][2],
                classification=cls,
                confidence=min(Decimal("0.98"), base_conf + (Decimal("0.05") if len(deduped) >= 4 else _ZERO)),
                amount_increased_pct=inc_pct,
                sample_transaction_ids=[r[3] for r in deduped[-5:] if r[3]],
            )
        )

    return sorted(patterns, key=lambda p: (p.classification != "discontinued", p.average_amount), reverse=True)
