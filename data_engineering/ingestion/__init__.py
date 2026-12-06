"""Data ingestion utilities: watermarks, synthetic generator, CSV and read-only Postgres extractors."""

from data_engineering.ingestion.csv_extractor import CSVExtractor
from data_engineering.ingestion.ingestion_manager import IngestionManager, IngestionResult
from data_engineering.ingestion.postgres_extractor import PostgresExtractor, pseudonymize_user_id
from data_engineering.ingestion.synthetic_generator import generate_synthetic_transactions
from data_engineering.ingestion.watermark import BatchRecord, WatermarkState, WatermarkStore

__all__ = [
    "BatchRecord",
    "CSVExtractor",
    "IngestionManager",
    "IngestionResult",
    "PostgresExtractor",
    "WatermarkState",
    "WatermarkStore",
    "generate_synthetic_transactions",
    "pseudonymize_user_id",
]
