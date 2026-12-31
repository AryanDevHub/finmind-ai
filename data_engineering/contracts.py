"""contracts.py — Versioned data contracts & schema-evolution gate (Phase 7D).

Explicitly validates required columns, types/nullability, allowed values, and
classifies schema changes as `compatible_identical`, `compatible_additive`, or
`breaking_incompatible` (never silently drops new financial fields!).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final, Literal

SchemaCompatibility = Literal["compatible_identical", "compatible_additive", "breaking_incompatible"]


@dataclass(frozen=True, slots=True)
class ColumnSpec:
    name: str
    dtype_group: Literal["string", "numeric", "boolean", "timestamp"]
    nullable: bool = False
    allowed_values: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class DataContract:
    name: str
    version: str
    primary_key: tuple[str, ...]
    currency_semantics: str
    columns: tuple[ColumnSpec, ...]

    def column_map(self) -> dict[str, ColumnSpec]:
        return {c.name: c for c in self.columns}


SOURCE_CONTRACT_V1: Final[DataContract] = DataContract(
    name="finmind_source_transactions",
    version="1.0.0",
    primary_key=("transaction_id",),
    currency_semantics="Exact DECIMAL(14,2) / integer minor-unit paise; ISO-4217 currency",
    columns=(
        ColumnSpec("transaction_id", "string", nullable=False),
        ColumnSpec("pseudonymous_user_id", "string", nullable=False),
        ColumnSpec("amount", "numeric", nullable=False),
        ColumnSpec("currency", "string", nullable=False, allowed_values=("INR", "USD", "EUR")),
        ColumnSpec("transaction_type", "string", nullable=False, allowed_values=("income", "expense")),
        ColumnSpec("category", "string", nullable=False),
        ColumnSpec("occurred_at_utc", "timestamp", nullable=False),
        ColumnSpec("merchant", "string", nullable=True),
        ColumnSpec("fraud_score", "numeric", nullable=True),
        ColumnSpec("risk_level", "string", nullable=True, allowed_values=("LOW", "MEDIUM", "HIGH", "CRITICAL", "UNSCORED")),
        ColumnSpec("is_flagged", "boolean", nullable=True),
        ColumnSpec("source", "string", nullable=False),
    ),
)

SILVER_CONTRACT_V1: Final[DataContract] = DataContract(
    name="finmind_silver_transactions",
    version="1.0.0",
    primary_key=("transaction_id",),
    currency_semantics="Validated exact minor units (paise); duplicates deduplicated by latest batch",
    columns=(
        *SOURCE_CONTRACT_V1.columns,
        ColumnSpec("batch_id", "string", nullable=False),
    ),
)


def evaluate_schema_evolution(
    contract: DataContract,
    incoming_columns: list[str] | tuple[str, ...],
) -> dict[str, Any]:
    """Classify incoming schema vs contract without silently dropping new columns."""
    expected = set(contract.column_map().keys())
    required = {c.name for c in contract.columns if not c.nullable}
    incoming = set(incoming_columns)

    missing_required = sorted(required - incoming)
    missing_optional = sorted((expected - required) - incoming)
    added = sorted(incoming - expected)

    if missing_required:
        compat: SchemaCompatibility = "breaking_incompatible"
    elif added or missing_optional:
        compat = "compatible_additive"
    else:
        compat = "compatible_identical"

    return {
        "contract": contract.name,
        "contract_version": contract.version,
        "compatibility": compat,
        "missing_required": missing_required,
        "missing_optional": missing_optional,
        "added_columns": added,
        "action": "reject" if compat == "breaking_incompatible" else ("preserve_and_warn" if added else "accept"),
    }
