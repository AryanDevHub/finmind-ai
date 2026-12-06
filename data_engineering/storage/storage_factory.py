"""Factory returning the configured StorageBackend (local or ADLS Gen2)."""
from __future__ import annotations

from data_engineering.config.settings import DEConfig, get_de_config
from data_engineering.storage.adls_storage import ADLSGen2Storage
from data_engineering.storage.base import StorageBackend
from data_engineering.storage.local_storage import LocalStorage


def get_storage(config: DEConfig | None = None) -> StorageBackend:
    cfg = config or get_de_config()
    if cfg.storage.backend == "adls":
        return ADLSGen2Storage(
            account_name=cfg.storage.account_name or "",
            container=cfg.storage.container,
            use_managed_identity=cfg.storage.use_managed_identity,
        )
    return LocalStorage(
        base_path=cfg.local_lake_root,
        container=cfg.storage.container,
    )
