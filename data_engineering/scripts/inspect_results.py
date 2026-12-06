"""Inspect Gold analytical tables and Warehouse SQL query results."""
from __future__ import annotations

import json

from data_engineering.config.settings import get_de_config
from data_engineering.warehouse.loaders import WarehouseLoader


def main() -> None:
    cfg = get_de_config("local")
    wh = WarehouseLoader(cfg.sqlite_warehouse_path)
    top_categories = wh.query("""
        SELECT c.category_name, COUNT(*) AS tx_count,
               ROUND(SUM(f.transaction_amount), 2) AS net_amount,
               SUM(f.is_flagged) AS flagged_count
        FROM fact_transactions f
        JOIN dim_category c ON f.category_key = c.category_key
        GROUP BY c.category_name
        ORDER BY tx_count DESC
    """)
    print("Category Breakdown (Warehouse SQL):")
    print(json.dumps(top_categories, indent=2))


if __name__ == "__main__":
    main()
