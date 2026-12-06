"""Tests for synthetic generation, CSV extraction, pseudonymization, and watermarks."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from data_engineering.ingestion.csv_extractor import CSVExtractor
from data_engineering.ingestion.postgres_extractor import pseudonymize_user_id
from data_engineering.ingestion.synthetic_generator import generate_synthetic_transactions
from data_engineering.ingestion.watermark import BatchRecord, WatermarkStore
from data_engineering.storage.local_storage import LocalStorage


def test_synthetic_generator_contains_refunds_and_edge_cases() -> None:
    df = generate_synthetic_transactions(num_records=2000, seed=7, duplicate_rate=0.01, invalid_rate=0.01, refund_rate=0.05)
    assert len(df) > 2000
    assert "pseudonymous_user_id" in df.columns
    assert "description" not in df.columns  # PII excluded
    assert (df["transaction_type"].isin(["refund", "reversal", "adjustment"])).any()


def test_csv_extractor_reads_generated_csv(tmp_path: Path) -> None:
    df = generate_synthetic_transactions(num_records=50, seed=1, duplicate_rate=0.0, invalid_rate=0.0)
    csv_file = tmp_path / "tx.csv"
    df.to_csv(csv_file, index=False)

    loaded = CSVExtractor().extract(csv_file)
    assert len(loaded) == 50
    assert set(["id", "pseudonymous_user_id", "amount", "currency"]).issubset(loaded.columns)


def test_pseudonymize_user_id_is_deterministic_and_irreversible() -> None:
    uid = "550e8400-e29b-41d4-a716-446655440000"
    p1 = pseudonymize_user_id(uid, "salt-a")
    p2 = pseudonymize_user_id(uid, "salt-a")
    p3 = pseudonymize_user_id(uid, "salt-b")
    assert p1 == p2
    assert p1 != p3
    assert uid not in p1
    assert p1.startswith("usr_")


def test_watermark_store_tracks_batches_and_advances(local_storage: LocalStorage) -> None:
    store = WatermarkStore(local_storage)
    assert store.get_watermark("synthetic") is None

    now = datetime.now(timezone.utc)
    store.save_batch(BatchRecord(batch_id="b1", source_name="synthetic", status="FAILED", started_at=now, error_message="boom"))
    failed = store.list_batches(status="FAILED")
    assert len(failed) == 1
    assert failed[0].batch_id == "b1"

    wm = store.advance_watermark("synthetic", now, "tx-999", "b2")
    assert wm.last_id == "tx-999"
    assert store.get_watermark("synthetic").last_batch_id == "b2"
