# FinMind AI — Data Engineering Module

Modular PySpark Medallion (Bronze / Silver / Gold) ETL, Data Quality & Quarantine, Incremental Watermarking, and Dimensional Data Warehouse for FinMind AI.

## Implementation Status

- **Implemented & Verified Locally:**
  - Synthetic financial transaction generator (100,000+ records with refunds/reversals, duplicates, and invalid rows)
  - Read-only PostgreSQL extractor (pseudonymous `user_id`, excludes `description` PII) & CSV extractor
  - Local Storage backend (`LocalStorage`)
  - PySpark Bronze (append-only, partitioned by `ingestion_date`), Silver (cleaning, UTC normalization, deterministic deduplication, Delta/Parquet upsert), and Gold (8 analytical datasets)
  - Declarative Data Quality Engine + Quarantine layer + Quality Report JSON
  - Star Schema Data Warehouse (`dim_user`, `dim_date`, `dim_category`, `dim_merchant`, `fact_transactions`)
  - Pipeline Execution Tracker & Watermark Store
- **Azure-Ready (Not Deployed / Not Provisioned):**
  - `storage/adls_storage.py` (ADLS Gen2 via `DefaultAzureCredential` / Managed Identity)
  - `databricks/notebooks/01..04` + `databricks/jobs/finmind_etl_job.json`
  - `azure/data_factory/` (`FinMind_Transaction_ETL` pipeline, linked services, datasets, disabled schedule trigger)

## Quickstart (Local Mode — No Azure Required)

```bash
# Install isolated DE dependencies
pip install -r data_engineering/requirements.txt

# 1. Generate synthetic data (optional standalone CSV)
python -m data_engineering.scripts.generate_data --records 100000

# 2. Run full local Medallion ETL + Warehouse load
python -m data_engineering.scripts.run_local_pipeline --records 100000

# 3. Validate & inspect results
python -m data_engineering.scripts.validate_pipeline
python -m data_engineering.scripts.inspect_results

# 4. Run Data Engineering unit & integration tests
pytest data_engineering/tests -v
```

## Architecture

```
PostgreSQL (RO) / CSV / Synthetic
        |
        v
  [Bronze Layer]  (append-only Parquet/Delta, batch_id + ingestion_date)
        |
        v
  [Silver Layer]  (PySpark cleaning, UTC, dedup, Quality Engine -> Quarantine)
        |
        +-----------------------+
        v                       v
  [Gold Layer]           [Star Schema DW]
  (8 analytical tables)  (dim_user, dim_date, dim_category, dim_merchant, fact_transactions)
```

## Data Quality Score Formula

```
quality_score = (valid_records / max(deduplicated_records, 1)) * 100.0
```

Negative amounts are **preserved** for `refund`, `reversal`, and `adjustment` transaction types, and **rejected** for `income` and `expense`.
