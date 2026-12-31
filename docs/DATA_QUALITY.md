# FinMind AI — Data Quality & Financial Reconciliation (Phase 7)

> Last updated: **2026-12-31** · Modules: [`contracts.py`](../data_engineering/contracts.py), [`reconciliation.py`](../data_engineering/quality/reconciliation.py)

## 1. Batch Accounting & Reconciliation Invariants

Every batch is checked with **exact integer minor units (paise via `Decimal`)**:
1. **Row accounting:** `source_rows == accepted_rows + duplicate_rows + quarantined_rows + filtered_rows`.
2. **Financial reconciliation:** `warehouse_loaded_paise == source_accepted_paise` (`paise_difference == 0`).
3. **Honest denominator:** `quality_rate_pct = accepted_rows / max(source_rows - duplicate_rows - filtered_rows, 1) * 100`. Invalid/quarantined rows are **never** removed from the denominator to inflate quality to `100%`.

## 2. Data Contracts & Schema Evolution

- `SOURCE_CONTRACT_V1` & `SILVER_CONTRACT_V1` define required columns, nullability, allowed values (`INR`/`USD`/`EUR`, `income`/`expense`, `LOW`/`MEDIUM`/`HIGH`/`CRITICAL`/`UNSCORED`), and primary keys.
- `evaluate_schema_evolution()` classifies changes as:
  - `compatible_identical` → `accept`
  - `compatible_additive` → `preserve_and_warn` (never silently drops new financial columns)
  - `breaking_incompatible` → `reject` (missing required columns)
