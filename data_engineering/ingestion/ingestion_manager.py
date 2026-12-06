"""Ingestion Manager coordinating extraction, batch IDs, and watermarks."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import pandas as pd

from data_engineering.config.settings import DEConfig, get_de_config
from data_engineering.ingestion.csv_extractor import CSVExtractor
from data_engineering.ingestion.postgres_extractor import PostgresExtractor
from data_engineering.ingestion.synthetic_generator import generate_synthetic_transactions
from data_engineering.ingestion.watermark import BatchRecord, WatermarkStore
from data_engineering.storage.base import StorageBackend
from data_engineering.storage.storage_factory import get_storage


@dataclass
class IngestionResult:
    batch_id: str
    source_name: str
    dataframe: pd.DataFrame
    records_extracted: int
    watermark_from: datetime | None
    watermark_to: datetime | None
    last_id_to: str | None


class IngestionManager:
    """Coordinates incremental extraction, batch tracking, and watermark reads."""

    def __init__(self, config: DEConfig | None = None, storage: StorageBackend | None = None) -> None:
        self.config = config or get_de_config()
        self.storage = storage or get_storage(self.config)
        self.watermarks = WatermarkStore(self.storage)

    def ingest(
        self,
        source: Literal["synthetic", "csv", "postgres"] = "synthetic",
        *,
        csv_path: str | Path | None = None,
        num_records: int = 100_000,
        seed: int = 42,
        incremental: bool = True,
        backfill_start: datetime | None = None,
        backfill_end: datetime | None = None,
        batch_id: str | None = None,
    ) -> IngestionResult:
        bid = batch_id or f"batch_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
        wm = self.watermarks.get_watermark(source) if (incremental and backfill_start is None) else None
        wm_from = wm.last_occurred_at if wm else backfill_start

        started_at = datetime.now(timezone.utc)
        batch_rec = BatchRecord(
            batch_id=bid,
            source_name=source,
            status="RUNNING",
            started_at=started_at,
            watermark_from=wm_from,
        )
        self.watermarks.save_batch(batch_rec)

        try:
            if source == "synthetic":
                start_dt = backfill_start or (wm_from + timedelta(seconds=1) if wm_from else None)
                end_dt = backfill_end or datetime.now(timezone.utc)
                df = generate_synthetic_transactions(
                    num_records=num_records,
                    seed=seed,
                    start_date=start_dt,
                    end_date=end_dt,
                )
            elif source == "csv":
                if not csv_path:
                    raise ValueError("csv_path is required when source='csv'")
                df = CSVExtractor().extract(csv_path)
            elif source == "postgres":
                if not self.config.postgres_ro_url:
                    raise ValueError("DE_POSTGRES_RO_URL must be set for source='postgres'")
                extractor = PostgresExtractor(
                    self.config.postgres_ro_url,
                    pseudonym_salt=self.config.ingestion.pseudonym_salt,
                )
                try:
                    df = extractor.extract_incremental(
                        since_occurred_at=wm_from,
                        since_id=wm.last_id if wm else None,
                        limit=self.config.ingestion.batch_size,
                    )
                finally:
                    extractor.dispose()
            else:
                raise ValueError(f"Unsupported ingestion source: {source}")

            wm_to: datetime | None = None
            last_id_to: str | None = None
            if not df.empty and "occurred_at" in df.columns:
                valid_ts = pd.to_datetime(df["occurred_at"], errors="coerce", utc=True)
                if valid_ts.notna().any():
                    max_idx = valid_ts.idxmax()
                    wm_to = valid_ts.loc[max_idx].to_pydatetime()
                    raw_id = df.loc[max_idx, "id"] if "id" in df.columns else None
                    last_id_to = str(raw_id) if pd.notna(raw_id) else None

            batch_rec.records_extracted = len(df)
            batch_rec.watermark_to = wm_to
            batch_rec.last_id_to = last_id_to
            self.watermarks.save_batch(batch_rec)

            return IngestionResult(
                batch_id=bid,
                source_name=source,
                dataframe=df,
                records_extracted=len(df),
                watermark_from=wm_from,
                watermark_to=wm_to,
                last_id_to=last_id_to,
            )
        except Exception as exc:
            batch_rec.status = "FAILED"
            batch_rec.completed_at = datetime.now(timezone.utc)
            batch_rec.error_message = str(exc)
            self.watermarks.save_batch(batch_rec)
            raise
