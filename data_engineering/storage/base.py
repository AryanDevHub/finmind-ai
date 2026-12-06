"""Abstract storage backend interface for Medallion lakehouse paths."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class StorageBackend(ABC):
    """Unified storage interface across Local filesystem and ADLS Gen2."""

    @abstractmethod
    def resolve_uri(self, *parts: str) -> str:
        """Return a Spark-readable URI or local path for the given path segments."""

    @abstractmethod
    def exists(self, relative_path: str) -> bool:
        """Check whether a path or prefix exists."""

    @abstractmethod
    def write_text(self, relative_path: str, content: str) -> str:
        """Write UTF-8 text and return the resolved path/URI."""

    @abstractmethod
    def read_text(self, relative_path: str) -> str:
        """Read UTF-8 text from the given relative path."""

    @abstractmethod
    def write_json(self, relative_path: str, payload: Any) -> str:
        """Serialize JSON payload and write it to storage."""

    @abstractmethod
    def read_json(self, relative_path: str) -> Any:
        """Read and parse JSON payload from storage."""

    @abstractmethod
    def list_files(self, relative_prefix: str) -> list[str]:
        """List relative file paths under the given prefix."""
