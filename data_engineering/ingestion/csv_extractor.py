"""CSV extractor for local and batch financial transaction files."""
from __future__ import annotations

from pathlib import Path

import pandas as pd


class CSVExtractor:
    """Reads CSV transaction exports into standardized pandas DataFrames."""

    def extract(self, csv_path: str | Path) -> pd.DataFrame:
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"CSV file not found: {path}")
        df = pd.read_csv(path, dtype={"id": str, "pseudonymous_user_id": str, "currency": str})
        if "currency" not in df.columns:
            df["currency"] = "INR"
        return df
