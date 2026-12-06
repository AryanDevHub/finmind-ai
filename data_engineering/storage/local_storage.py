"""Local filesystem implementation of StorageBackend."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from data_engineering.storage.base import StorageBackend


class LocalStorage(StorageBackend):
    """Stores Medallion layers and metadata under a local root directory."""

    def __init__(self, base_path: str | Path, container: str = "finmind-data") -> None:
        self.base_path = Path(base_path).resolve()
        self.container = container
        self.root = self.base_path / container
        self.root.mkdir(parents=True, exist_ok=True)

    def _target(self, *parts: str) -> Path:
        clean = [p.strip("/\\") for p in parts if p and p.strip("/\\")]
        target = (self.root.joinpath(*clean)).resolve()
        if target != self.root and self.root not in target.parents:
            raise ValueError(f"Path traversal rejected: {parts}")
        return target

    def resolve_uri(self, *parts: str) -> str:
        return str(self._target(*parts))

    def exists(self, relative_path: str) -> bool:
        return self._target(relative_path).exists()

    def write_text(self, relative_path: str, content: str) -> str:
        p = self._target(relative_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return str(p)

    def read_text(self, relative_path: str) -> str:
        return self._target(relative_path).read_text(encoding="utf-8")

    def write_json(self, relative_path: str, payload: Any) -> str:
        return self.write_text(relative_path, json.dumps(payload, indent=2, default=str))

    def read_json(self, relative_path: str) -> Any:
        return json.loads(self.read_text(relative_path))

    def list_files(self, relative_prefix: str) -> list[str]:
        base = self._target(relative_prefix)
        if not base.exists():
            return []
        if base.is_file():
            return [base.relative_to(self.root).as_posix()]
        return sorted(p.relative_to(self.root).as_posix() for p in base.rglob("*") if p.is_file())
