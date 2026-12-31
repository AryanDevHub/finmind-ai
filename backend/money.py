"""money.py — Canonical currency, minor-unit, rounding, timezone, and Indian FY conventions.

Authoritative financial arithmetic in Python must use Decimal or integer minor units (paise),
never binary float. All statutory tax and currency rounding uses ROUND_HALF_UP.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Final
from zoneinfo import ZoneInfo

CURRENCY_CODE: Final[str] = "INR"
CURRENCY_SYMBOL: Final[str] = "₹"
DEFAULT_TIMEZONE: Final[str] = "Asia/Kolkata"
MINOR_UNITS_PER_MAJOR: Final[int] = 100  # 1 INR = 100 paise
PAISE_QUANT: Final[Decimal] = Decimal("0.01")
RUPEE_QUANT: Final[Decimal] = Decimal("1")


def to_decimal(value: Decimal | int | str | None) -> Decimal | None:
    """Strictly parse a monetary value into Decimal. Rejects NaN/Infinity; preserves None as None."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid monetary amount")
    try:
        d = value if isinstance(value, Decimal) else Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid monetary amount: {value!r}") from exc
    if not d.is_finite():
        raise ValueError(f"Non-finite monetary amount: {value!r}")
    return d


def to_paise(amount: Decimal | int | str) -> int:
    """Convert major INR units to integer paise using ROUND_HALF_UP."""
    d = to_decimal(amount)
    if d is None:
        raise ValueError("Amount cannot be None")
    return int((d * MINOR_UNITS_PER_MAJOR).quantize(RUPEE_QUANT, rounding=ROUND_HALF_UP))


def from_paise(paise: int) -> Decimal:
    """Convert integer paise back to exact 2-decimal-place Decimal INR."""
    if not isinstance(paise, int) or isinstance(paise, bool):
        raise TypeError("paise must be an int")
    return (Decimal(paise) / Decimal(MINOR_UNITS_PER_MAJOR)).quantize(PAISE_QUANT, rounding=ROUND_HALF_UP)


def round_rupee(amount: Decimal | int | str) -> Decimal:
    """Round INR amount to the nearest whole rupee (ROUND_HALF_UP)."""
    d = to_decimal(amount)
    if d is None:
        raise ValueError("Amount cannot be None")
    return d.quantize(RUPEE_QUANT, rounding=ROUND_HALF_UP)


def indian_financial_year(dt: datetime | date, tz_name: str = DEFAULT_TIMEZONE) -> str:
    """Return Indian Financial Year string 'FY YYYY-YY' (April 1 – March 31) in app timezone."""
    if isinstance(dt, datetime):
        local_date = dt.astimezone(ZoneInfo(tz_name)).date() if dt.tzinfo else dt.date()
    else:
        local_date = dt
    start_year = local_date.year if local_date.month >= 4 else local_date.year - 1
    return f"FY {start_year}-{str(start_year + 1)[-2:]}"


def financial_year_bounds(fy: str) -> tuple[date, date]:
    """Return inclusive (start_date, end_date) for 'FY YYYY-YY'."""
    import re

    m = re.fullmatch(r"FY\s*(\d{4})-(\d{2})", fy.strip())
    if not m:
        raise ValueError(f"Invalid Indian financial year format: {fy!r}")
    start_year = int(m.group(1))
    end_suffix = int(m.group(2))
    if (start_year + 1) % 100 != end_suffix:
        raise ValueError(f"Mismatched Indian financial year suffix: {fy!r}")
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)
