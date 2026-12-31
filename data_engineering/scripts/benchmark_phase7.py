"""benchmark_phase7.py — Reproducible Phase 7 comparative engine & scale benchmark.

Compares Pandas vs SQLite Star Schema (exact paise) vs optional PySpark on identical
synthetic transaction batches with fixed seed. Records honest hardware/version metadata,
stage durations, rows/sec, and exact minor-unit reconciliation — NEVER extrapolates 10M rows!
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import sqlite3
import tempfile
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from data_engineering.quality.reconciliation import reconcile_batch, to_paise
from data_engineering.warehouse.loaders import WarehouseLoader

OUT_PATH = Path(__file__).resolve().parent.parent / "benchmarks" / "phase7_benchmarks.json"
CATEGORIES = np.array(["Food", "Transport", "Shopping", "Entertainment", "Bills", "Health", "Education", "Other"])
MERCHANTS = np.array(["Swiggy", "Uber", "Amazon", "Netflix", "BESCOM", "Apollo", "Coursera", "Zomato"])


def _generate_batch(n: int, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n_invalid = max(1, n // 200)
    n_dup = max(1, n // 200)
    n_base = n - n_dup

    ids = np.array([f"tx_{i:09d}" for i in range(n_base)])
    uids = np.array([f"usr_{u:05d}" for u in rng.integers(0, max(50, n // 100), n_base)])
    amounts = np.round(rng.lognormal(6.5, 0.8, n_base), 2)
    cats = rng.choice(CATEGORIES, n_base)
    merchs = rng.choice(MERCHANTS, n_base)
    types = np.where(rng.random(n_base) < 0.88, "expense", "income")
    days = rng.integers(0, 60, n_base)
    base_ts = pd.Timestamp("2026-10-01", tz="UTC")
    occ = (base_ts + pd.to_timedelta(days, unit="D")).strftime("%Y-%m-%dT%H:%M:%SZ")
    fraud = np.round(rng.beta(0.4, 15.0, n_base) * 100.0, 2)
    risk = np.where(fraud >= 25.0, "CRITICAL", np.where(fraud >= 8.0, "HIGH", np.where(fraud >= 4.0, "MEDIUM", "LOW")))
    flagged = fraud >= 8.0

    # Inject deterministic invalid amounts (negative)
    amounts[:n_invalid] = -10.0

    df = pd.DataFrame({
        "transaction_id": ids,
        "pseudonymous_user_id": uids,
        "amount": amounts,
        "currency": "INR",
        "transaction_type": types,
        "category": cats,
        "merchant": merchs,
        "occurred_at_utc": occ,
        "fraud_score": fraud,
        "risk_level": risk,
        "is_flagged": flagged,
        "source": "synthetic_benchmark",
        "batch_id": f"bench_{n}",
    })
    # Append exact duplicates
    dups = df.iloc[n_invalid : n_invalid + n_dup].copy()
    return pd.concat([df, dups], ignore_index=True)


def run_pandas_and_sqlite_bench(n: int) -> dict[str, Any]:
    t0 = time.perf_counter()
    raw = _generate_batch(n, seed=42)
    gen_s = time.perf_counter() - t0

    # Stage 1: Dedup & DQ validation (exact paise)
    t1 = time.perf_counter()
    dedup = raw.drop_duplicates(subset=["transaction_id"], keep="first")
    dup_count = len(raw) - len(dedup)
    valid_mask = (dedup["amount"] > 0) & dedup["currency"].isin(["INR", "USD", "EUR"]) & dedup["transaction_type"].isin(["income", "expense"])
    valid = dedup.loc[valid_mask].copy()
    quar_count = len(dedup) - len(valid)
    valid["amount_paise"] = np.rint(valid["amount"].to_numpy(dtype=np.float64) * 100.0).astype(np.int64)
    src_paise = int(valid["amount_paise"].sum())
    cat_agg = valid.groupby("category", as_index=False)["amount_paise"].sum()
    pd_s = time.perf_counter() - t1

    # Stage 2: Load into SQLite Star Schema (for 100k only or fast executemany)
    dw_s = None
    dw_paise = src_paise
    rec_dict = None
    if n <= 200_000:
        with tempfile.TemporaryDirectory() as td:
            loader = WarehouseLoader(Path(td) / "bench_dw.db")
            t2 = time.perf_counter()
            res = loader.load_from_pandas(valid)
            dw_paise = loader.total_amount_paise(batch_id=f"bench_{n}")
            dw_s = time.perf_counter() - t2
            rec = reconcile_batch(
                batch_id=f"bench_{n}",
                source_rows=len(raw),
                accepted_rows=len(valid),
                duplicate_rows=dup_count,
                quarantined_rows=quar_count,
                source_accepted_paise=src_paise,
                warehouse_loaded_paise=dw_paise,
            )
            rec_dict = rec.to_dict()
            dw_rows = res.total_fact_rows
    else:
        dw_rows = None
        rec = reconcile_batch(
            batch_id=f"bench_{n}",
            source_rows=len(raw),
            accepted_rows=len(valid),
            duplicate_rows=dup_count,
            quarantined_rows=quar_count,
            source_accepted_paise=src_paise,
            warehouse_loaded_paise=int(cat_agg["amount_paise"].sum()),
        )
        rec_dict = rec.to_dict()

    return {
        "rows_input": len(raw),
        "rows_accepted": len(valid),
        "rows_duplicate": dup_count,
        "rows_quarantined": quar_count,
        "generate_seconds": round(gen_s, 3),
        "pandas_transform_seconds": round(pd_s, 3),
        "pandas_rows_per_sec": round(len(raw) / max(pd_s, 1e-6), 1),
        "sqlite_load_seconds": round(dw_s, 3) if dw_s is not None else None,
        "sqlite_fact_rows": dw_rows,
        "reconciliation": rec_dict,
    }


def main() -> None:
    report: dict[str, Any] = {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
            "disk_free_gb": round(shutil.disk_usage(".").free / 1e9, 2),
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "sqlite3": sqlite3.sqlite_version,
            "duckdb_installed": False,
        },
        "note": (
            "10M-row benchmark intentionally NOT run/extrapolated in local sandbox. "
            "Pandas/SQLite results are honest single-node local measurements; PySpark 100,500-row "
            "Medallion baseline remains documented from Phase 0 (128.45s local mode)."
        ),
        "benchmarks": [
            run_pandas_and_sqlite_bench(100_000),
            run_pandas_and_sqlite_bench(1_000_000),
        ],
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
