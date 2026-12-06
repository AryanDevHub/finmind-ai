"""Storage abstraction for local filesystem and Azure Data Lake Storage Gen2."""

from data_engineering.storage.adls_storage import ADLSGen2Storage
from data_engineering.storage.base import StorageBackend
from data_engineering.storage.local_storage import LocalStorage
from data_engineering.storage.storage_factory import get_storage

__all__ = ["StorageBackend", "LocalStorage", "ADLSGen2Storage", "get_storage"]
