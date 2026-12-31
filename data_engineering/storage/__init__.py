"""Storage abstraction for local filesystem and Azure Data Lake Storage Gen2.

Uses lazy imports so environments without Azure SDKs can still use `LocalStorage`.
"""
from __future__ import annotations

from typing import Any

__all__ = ["StorageBackend", "LocalStorage", "ADLSGen2Storage", "get_storage"]


def __getattr__(name: str) -> Any:
    if name == "ADLSGen2Storage":
        from data_engineering.storage.adls_storage import ADLSGen2Storage

        return ADLSGen2Storage
    if name == "StorageBackend":
        from data_engineering.storage.base import StorageBackend

        return StorageBackend
    if name == "LocalStorage":
        from data_engineering.storage.local_storage import LocalStorage

        return LocalStorage
    if name == "get_storage":
        from data_engineering.storage.storage_factory import get_storage

        return get_storage
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
