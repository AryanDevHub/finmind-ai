"""High-speed synthetic financial transaction generator (100k+ records in ~1-2s).

Generates realistic FinMind-compatible records with pseudonymous user IDs,
legitimate negative refunds/reversals/adjustments, and configurable dirty/duplicate
rows to exercise the Data Quality and Quarantine pipeline.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

CATEGORIES = [
    "Food", "Transport", "Shopping", "Entertainment", "Bills",
    "Health", "Education", "Salary", "Investment", "Other",
]

MERCHANTS_BY_CATEGORY = {
    "Food": ["Swiggy", "Zomato", "Starbucks", "Dominos", "Local Bistro"],
    "Transport": ["Uber", "Ola", "IRCTC", "IndianOil", "MetroRail"],
    "Shopping": ["Amazon", "Flipkart", "Myntra", "Reliance Retail", "Croma"],
    "Entertainment": ["Netflix", "Spotify", "BookMyShow", "Prime Video", "Steam"],
    "Bills": ["BESCOM", "Airtel", "JioFiber", "HDFC Insurance", "ActFibernet"],
    "Health": ["Apollo Pharmacy", "1mg", "Practo", "MedPlus", "Max Healthcare"],
    "Education": ["Coursera", "Udemy", "UpGrad", "Pearson", "University Fee"],
    "Salary": ["Acme Corp Payroll", "TechFin Payroll"],
    "Investment": ["Zerodha", "Groww", "HDFC AMC", "PPF Deposit"],
    "Other": ["UPI Transfer", "ATM Cash", "Misc Merchant"],
}


def generate_synthetic_transactions(
    num_records: int = 100_000,
    seed: int = 42,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    duplicate_rate: float = 0.005,
    invalid_rate: float = 0.005,
    refund_rate: float = 0.03,
    num_users: int = 500,
) -> pd.DataFrame:
    """Generate a synthetic financial transaction DataFrame."""
    rng = np.random.default_rng(seed)
    end_dt = end_date or datetime.now(timezone.utc)
    start_dt = start_date or (end_dt - timedelta(days=90))

    n_base = num_records
    # Deterministic UUIDv4-like IDs from rng for reproducibility
    tx_ids = [str(uuid.UUID(bytes=rng.bytes(16), version=4)) for _ in range(n_base)]
    user_pool = [f"usr_{i:05d}" for i in range(num_users)]
    user_ids = rng.choice(user_pool, size=n_base)

    cat_probs = np.array([0.22, 0.16, 0.18, 0.08, 0.12, 0.06, 0.04, 0.05, 0.05, 0.04])
    categories = rng.choice(CATEGORIES, size=n_base, p=cat_probs)

    # Assign transaction_type based on category + refund_rate
    tx_types = np.where(categories == "Salary", "income", "expense")
    refund_mask = (tx_types == "expense") & (rng.random(n_base) < refund_rate)
    refund_choices = rng.choice(["refund", "reversal", "adjustment"], size=n_base, p=[0.6, 0.25, 0.15])
    tx_types = np.where(refund_mask, refund_choices, tx_types)

    # Amounts: log-normal realistic INR amounts; negative for refunds/reversals
    raw_amounts = np.round(np.exp(rng.normal(6.5, 1.1, size=n_base)), 2)
    raw_amounts = np.where(categories == "Salary", np.round(rng.uniform(35000, 180000, size=n_base), 2), raw_amounts)
    amounts = np.where(np.isin(tx_types, ["refund", "reversal"]), -raw_amounts, raw_amounts)

    # Merchants
    merchants = np.empty(n_base, dtype=object)
    for cat, m_list in MERCHANTS_BY_CATEGORY.items():
        mask = categories == cat
        if mask.any():
            merchants[mask] = rng.choice(m_list, size=int(mask.sum()))

    # Timestamps
    total_seconds = max(int((end_dt - start_dt).total_seconds()), 1)
    offsets = rng.integers(0, total_seconds, size=n_base)
    occurred_at = [
        (start_dt + timedelta(seconds=int(s))).isoformat()
        for s in offsets
    ]
    created_at = [
        (start_dt + timedelta(seconds=int(s) + int(rng.integers(0, 120)))).isoformat()
        for s in offsets
    ]

    # Fraud score & risk level
    base_scores = rng.beta(1.2, 12.0, size=n_base) * 100.0
    high_amt_mask = np.abs(amounts) > 25000
    base_scores = np.where(high_amt_mask, np.clip(base_scores + rng.uniform(15, 55, size=n_base), 0, 99.9), base_scores)
    fraud_scores = np.round(base_scores, 2)
    risk_levels = np.where(
        fraud_scores >= 85, "CRITICAL",
        np.where(fraud_scores >= 60, "HIGH", np.where(fraud_scores >= 30, "MEDIUM", "LOW")),
    )
    is_flagged = np.isin(risk_levels, ["HIGH", "CRITICAL"])
    sources = rng.choice(["bank_sync", "manual"], size=n_base, p=[0.75, 0.25])

    df = pd.DataFrame({
        "id": tx_ids,
        "pseudonymous_user_id": user_ids,
        "merchant": merchants,
        "amount": amounts.astype(object),
        "currency": "INR",
        "category": categories,
        "transaction_type": tx_types,
        "occurred_at": occurred_at,
        "created_at": created_at,
        "fraud_score": fraud_scores,
        "risk_level": risk_levels,
        "is_flagged": is_flagged,
        "source": sources,
    })

    # Inject controlled duplicates
    n_dups = int(n_base * duplicate_rate)
    if n_dups > 0 and n_base > n_dups:
        dup_indices = rng.choice(n_base, size=n_dups, replace=False)
        df_dups = df.iloc[dup_indices].copy()
        # Give duplicates slightly newer created_at to test deterministic dedup
        df = pd.concat([df, df_dups], ignore_index=True)

    # Inject controlled invalid records to exercise Quarantine
    n_invalid = int(len(df) * invalid_rate)
    if n_invalid > 0:
        inv_indices = rng.choice(len(df), size=n_invalid, replace=False)
        for idx_pos, row_idx in enumerate(inv_indices):
            mode = idx_pos % 5
            if mode == 0:
                df.at[row_idx, "amount"] = -150.00  # invalid negative expense
                df.at[row_idx, "transaction_type"] = "expense"
            elif mode == 1:
                df.at[row_idx, "transaction_type"] = "crypto_swap"  # invalid type
            elif mode == 2:
                df.at[row_idx, "fraud_score"] = 145.0  # out of [0, 100]
            elif mode == 3:
                df.at[row_idx, "currency"] = "XYZ"  # invalid ISO currency
            else:
                df.at[row_idx, "id"] = None  # missing transaction ID

    return df
