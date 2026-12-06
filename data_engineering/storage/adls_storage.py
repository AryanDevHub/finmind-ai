"""Azure Data Lake Storage Gen2 implementation of StorageBackend.

Uses DefaultAzureCredential (Managed Identity in Azure, Azure CLI / Workload Identity
in dev) or an explicit SAS/account key only from environment variables—never hardcoded.
"""
from __future__ import annotations

import json
import os
from typing import Any

from data_engineering.storage.base import StorageBackend


class ADLSGen2Storage(StorageBackend):
    """ADLS Gen2 adapter using abfss:// URIs for Spark and azure-storage-file-datalake for metadata."""

    def __init__(
        self,
        account_name: str,
        container: str = "finmind-data",
        use_managed_identity: bool = True,
    ) -> None:
        if not account_name:
            raise ValueError("AZURE_STORAGE_ACCOUNT_NAME must be configured for ADLS Gen2.")
        self.account_name = account_name
        self.container = container
        self.use_managed_identity = use_managed_identity
        self._service_client: Any = None

    def _get_service_client(self) -> Any:
        if self._service_client is not None:
            return self._service_client
        from azure.identity import DefaultAzureCredential
        from azure.storage.filedatalake import DataLakeServiceClient

        account_url = f"https://{self.account_name}.dfs.core.windows.net"
        credential: Any
        if self.use_managed_identity:
            credential = DefaultAzureCredential()
        else:
            credential = os.getenv("AZURE_STORAGE_SAS_TOKEN") or DefaultAzureCredential()
        self._service_client = DataLakeServiceClient(account_url=account_url, credential=credential)
        return self._service_client

    def _fs_client(self) -> Any:
        return self._get_service_client().get_file_system_client(file_system=self.container)

    def resolve_uri(self, *parts: str) -> str:
        clean = "/".join(p.strip("/\\") for p in parts if p and p.strip("/\\"))
        base = f"abfss://{self.container}@{self.account_name}.dfs.core.windows.net"
        return f"{base}/{clean}" if clean else base

    def exists(self, relative_path: str) -> bool:
        clean = relative_path.strip("/\\")
        client = self._fs_client().get_path_client(clean)
        return bool(client.exists())

    def write_text(self, relative_path: str, content: str) -> str:
        clean = relative_path.strip("/\\")
        file_client = self._fs_client().get_file_client(clean)
        file_client.upload_data(content.encode("utf-8"), overwrite=True)
        return self.resolve_uri(clean)

    def read_text(self, relative_path: str) -> str:
        clean = relative_path.strip("/\\")
        file_client = self._fs_client().get_file_client(clean)
        return file_client.download_file().readall().decode("utf-8")

    def write_json(self, relative_path: str, payload: Any) -> str:
        return self.write_text(relative_path, json.dumps(payload, indent=2, default=str))

    def read_json(self, relative_path: str) -> Any:
        return json.loads(self.read_text(relative_path))

    def list_files(self, relative_prefix: str) -> list[str]:
        clean = relative_prefix.strip("/\\")
        paths = self._fs_client().get_paths(path=clean)
        return sorted(p.name for p in paths if not p.is_directory)
