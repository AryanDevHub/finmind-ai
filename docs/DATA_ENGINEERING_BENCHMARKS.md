# FinMind AI — Data Engineering & Comparative Engine Benchmarks (Phase 7)

> Last updated: **2026-12-31** · Machine-readable report: [`data_engineering/benchmarks/phase7_benchmarks.json`](../data_engineering/benchmarks/phase7_benchmarks.json)
> Reproducible runner: `.\venv\Scripts\python.exe -m data_engineering.scripts.benchmark_phase7`

## 1. Environment

- **OS / Python:** Windows 11 (`10.0.26300`), Python `3.13.2`
- **Hardware:** `12` CPU cores, `40.54 GB` free disk
- **Libraries:** Pandas `2.3.3`, NumPy `2.4.6`, SQLite `3.45.3`, OpenJDK `25.0.2` (`duckdb` not installed)

## 2. Measured Results

| Engine & Scope | Rows Input | Accepted / Dup / Quar | Transform Time | Throughput | SQLite Star Load | Exact Paise Reconciled | Quality Rate |
|---|---|---|---|---|---|---|---|
| **Pandas + SQLite Star Schema** | `100,000` | `99,000 / 500 / 500` | **`0.166 s`** | **`603,969 rows/s`** | **`6.208 s`** (`99,000` facts) | **`0 paise diff`** (`passed`) | `99.5%` |
| **Pandas Transform + Agg** | `1,000,000` | `990,000 / 5,000 / 5,000` | **`1.797 s`** | **`556,332 rows/s`** | Not run (`>200k`) | **`0 paise diff`** (`passed`) | `99.5%` |
| **PySpark Local Medallion (Phase 0)** | `100,500` | `99,501 / 500 / 499` | `128.45 s` *(full Bronze→Silver→DQ→Gold)* | `~782 rows/s` | Included | N/A *(pre-Phase 7 float)* | `99.5%` |

## 3. Honest Engineering Assessment

- **Pandas beats local-mode PySpark dramatically at 100k–1M rows** because single-node JVM startup, Catalyst planning, shuffle barriers, and multi-stage Parquet writes dominate runtime on datasets that fit easily in RAM.
- **Why keep PySpark?** Distributed horizontal scaling, partitioned Parquet Medallion lakes, and direct cloud portability (Azure Databricks / ADLS Gen2 templates) when data grows past single-node memory.
- **10M-row note:** **Intentionally NOT executed and NOT extrapolated** in this local sandbox.
- **Local-mode disclaimer:** Single-node PySpark (`local[*]`) is **not** a distributed cluster benchmark.
