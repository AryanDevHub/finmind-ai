"""Typed configuration loader for FinMind Data Engineering (local + Azure)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG_DIR = Path(__file__).resolve().parent


class StorageConfig(BaseModel):
    backend: Literal["local", "adls"] = "local"
    local_base_path: str = "data_engineering/local_lake"
    container: str = "finmind-data"
    account_name: str | None = None
    use_managed_identity: bool = True


class SparkConfig(BaseModel):
    app_name: str = "FinMindDataEngineering"
    master: str = "local[*]"
    shuffle_partitions: int = 4
    enable_delta: bool = False
    driver_memory: str = "2g"


class IngestionConfig(BaseModel):
    default_source: Literal["synthetic", "postgres", "csv"] = "synthetic"
    batch_size: int = 50_000
    watermark_lookback_minutes: int = 5
    pseudonym_salt: str = "finmind-de-local-salt"


class WarehouseConfig(BaseModel):
    backend: Literal["sqlite", "postgres"] = "sqlite"
    sqlite_path: str = "data_engineering/local_lake/warehouse/finmind_dw.db"
    schema_name: str = "dw"


class DEConfig(BaseModel):
    environment: Literal["local", "azure"] = "local"
    storage: StorageConfig = Field(default_factory=StorageConfig)
    spark: SparkConfig = Field(default_factory=SparkConfig)
    ingestion: IngestionConfig = Field(default_factory=IngestionConfig)
    warehouse: WarehouseConfig = Field(default_factory=WarehouseConfig)
    postgres_ro_url: str | None = None

    def resolve_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (REPO_ROOT / p)

    @property
    def local_lake_root(self) -> Path:
        return self.resolve_path(self.storage.local_base_path)

    @property
    def sqlite_warehouse_path(self) -> Path:
        return self.resolve_path(self.warehouse.sqlite_path)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = _deep_merge(merged[k], v)
        else:
            merged[k] = v
    return merged


@lru_cache(maxsize=4)
def get_de_config(env: str | None = None) -> DEConfig:
    """Load YAML config for `env` ('local' or 'azure') and apply env var overrides."""
    target_env = (env or os.getenv("DE_ENV", "local")).strip().lower()
    yaml_path = CONFIG_DIR / f"{target_env}.yaml"
    raw: dict[str, Any] = {}
    if yaml_path.exists():
        raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}

    env_overrides: dict[str, Any] = {"storage": {}, "spark": {}, "ingestion": {}, "warehouse": {}}
    if val := os.getenv("DE_STORAGE_BACKEND"):
        env_overrides["storage"]["backend"] = val
    if val := os.getenv("DE_LOCAL_LAKE_PATH"):
        env_overrides["storage"]["local_base_path"] = val
    if val := os.getenv("AZURE_STORAGE_ACCOUNT_NAME"):
        env_overrides["storage"]["account_name"] = val
    if val := os.getenv("AZURE_STORAGE_CONTAINER"):
        env_overrides["storage"]["container"] = val
    if val := os.getenv("DE_ENABLE_DELTA"):
        env_overrides["spark"]["enable_delta"] = val.lower() in ("1", "true", "yes")
    if val := os.getenv("DE_PSEUDONYM_SALT"):
        env_overrides["ingestion"]["pseudonym_salt"] = val
    if val := os.getenv("DE_WAREHOUSE_BACKEND"):
        env_overrides["warehouse"]["backend"] = val
    if val := os.getenv("DE_WAREHOUSE_SQLITE_PATH"):
        env_overrides["warehouse"]["sqlite_path"] = val

    merged = _deep_merge(raw, {k: v for k, v in env_overrides.items() if v})
    if ro_url := os.getenv("DE_POSTGRES_RO_URL"):
        merged["postgres_ro_url"] = ro_url
    return DEConfig.model_validate(merged)
