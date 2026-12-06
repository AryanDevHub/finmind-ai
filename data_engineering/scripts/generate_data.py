"""Generate synthetic financial transaction dataset (CSV).

Usage:
    python -m data_engineering.scripts.generate_data --records 100000
"""
from __future__ import annotations

import argparse
from pathlib import Path

from data_engineering.ingestion.synthetic_generator import generate_synthetic_transactions


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic financial transactions CSV.")
    parser.add_argument("--records", type=int, default=100_000, help="Base number of transactions to generate.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=str, default="data_engineering/local_lake/raw_synthetic_transactions.csv")
    args = parser.parse_args()

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = generate_synthetic_transactions(num_records=args.records, seed=args.seed)
    df.to_csv(out_path, index=False)
    print(f"Generated {len(df):,} synthetic transaction records -> {out_path}")


if __name__ == "__main__":
    main()
