# FinMind AI — Data Lineage (Phase 7)

> Last updated: **2026-12-31** · Module: [`data_engineering/lineage.py`](../data_engineering/lineage.py)

## OpenLineage-Compatible JSONL Events

- Emits lightweight JSONL events (`START`, `COMPLETE`, `FAIL`) referencing OpenLineage spec `1-0-5`.
- Captures `runId`, `job` (`namespace: finmind-medallion`), `inputs`, `outputs`, `batch_id`, `transformation_version`, `row_counts`, `quality_summary`, and truncated `error_message`.
- **Privacy boundary:** Raw transaction descriptions, PANs, documents, and unpseudonymized user IDs are **never** written into lineage logs.
- No separate lineage server (e.g., Marquez) is deployed, keeping the operational stack lean.
