"""reconciliation.py — Exact minor-unit financial reconciliation & row accounting (Phase 7D).

Uses Python `Decimal` converted to integer minor units (paise) — NEVER binary float!
Verifies:
  1. Row accounting: source_total == accepted + duplicates + quarantined + filtered
  2. Financial total: accepted_silver_paise == warehouse_fact_paise (per currency)
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any


def to_paise(value: Any) -> int:
    """Convert any string/Decimal/int/float monetary amount strictly to integer paise."""
    if value is None:
        raise ValueError("Cannot convert None to paise")
    try:
        d = value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation as e:
        raise ValueError(f"Invalid monetary amount: {value!r}") from e
    return int((d * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True, slots=True)
class BatchReconciliationReport:
    batch_id: str
    source_rows: int
    accepted_rows: int
    duplicate_rows: int
    quarantined_rows: int
    filtered_rows: int
    row_accounting_balanced: bool
    source_accepted_paise: int
    warehouse_loaded_paise: int
    paise_difference: int
    financial_reconciled: bool
    quality_rate_pct: float
    denominator_note: str
    passed: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def reconcile_batch(
    *,
    batch_id: str,
    source_rows: int,
    accepted_rows: int,
    duplicate_rows: int,
    quarantined_rows: int,
    filtered_rows: int = 0,
    source_accepted_paise: int,
    warehouse_loaded_paise: int,
) -> BatchReconciliationReport:
    """Fail-closed accounting & financial reconciliation check for one ETL batch."""
    accounted = accepted_rows + duplicate_rows + quarantined_rows + filtered_rows
    rows_ok = accounted == source_rows
    diff = warehouse_loaded_paise - source_accepted_paise
    fin_ok = diff == 0
    # Honest denominator: accepted / max(source - duplicates - filtered, 1)
    dedup_denom = max(source_rows - duplicate_rows - filtered_rows, 1)
    q_rate = round((accepted_rows / dedup_denom) * 100.0, 2)
    return BatchReconciliationReport(
        batch_id=batch_id,
        source_rows=source_rows,
        accepted_rows=accepted_rows,
        duplicate_rows=duplicate_rows,
        quarantined_rows=quarantined_rows,
        filtered_rows=filtered_rows,
        row_accounting_balanced=rows_ok,
        source_accepted_paise=source_accepted_paise,
        warehouse_loaded_paise=warehouse_loaded_paise,
        paise_difference=diff,
        financial_reconciled=fin_ok,
        quality_rate_pct=q_rate,
        denominator_note="quality_rate_pct = accepted_rows / (source_rows - duplicate_rows - filtered_rows) * 100; invalid rows are NOT hidden from denominator.",
        passed=rows_ok and fin_ok,
    )
