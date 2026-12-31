"""storage.py — Encrypted document storage abstraction (outside public web root).

Implements `EncryptedLocalStorage` using randomized UUIDv4 object keys, atomic temp-file writes,
versioned AES-256-GCM envelope encryption (`backend/encryption.py`), strict path-traversal guards,
and best-effort overwrite-before-unlink deletion. A Protocol enables future S3-compatible adapters.
"""
from __future__ import annotations

import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Protocol

from backend import encryption
from backend.settings import REPO_ROOT, get_settings

log = logging.getLogger("finmind.docs.storage")


class DocumentStorage(Protocol):
    def put_encrypted(self, *, user_id: uuid.UUID, plaintext_bytes: bytes) -> str:
        """Encrypt and persist bytes; return opaque internal storage key."""
        ...

    def get_decrypted(self, storage_key: str) -> bytes:
        """Load and decrypt stored document bytes by opaque storage key."""
        ...

    def delete(self, storage_key: str) -> bool:
        """Delete stored object with best-effort zero-overwrite before unlink.

        NOTE: On SSDs, copy-on-write filesystems, or backup snapshots, overwriting before
        unlink does NOT guarantee physical erasure. Use disk-level encryption and key
        destruction for cryptographic erasure in production.
        """
        ...


class EncryptedLocalStorage:
    """Stores AES-256-GCM encrypted document payloads on local disk outside any public web root."""

    def __init__(self, root_dir: Path | None = None) -> None:
        settings = get_settings()
        base = root_dir or Path(settings.documents_storage_dir)
        if not base.is_absolute():
            base = (REPO_ROOT / base).resolve()
        else:
            base = base.resolve()
        self.root_dir = base
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, storage_key: str) -> Path:
        if not storage_key or ".." in storage_key or storage_key.startswith(("/", "\\")):
            raise ValueError("Invalid storage key")
        target = (self.root_dir / storage_key).resolve()
        if not str(target).startswith(str(self.root_dir) + os.sep):
            raise ValueError("Storage key escaped storage root")
        return target

    def put_encrypted(self, *, user_id: uuid.UUID, plaintext_bytes: bytes) -> str:
        import base64

        # Randomized opaque key partitioned by tenant UUID (no original filename ever on disk!)
        object_id = uuid.uuid4().hex
        key = f"{user_id.hex}/{object_id}.enc"
        dest = self._safe_path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)

        # Base64-encode binary payload before versioned AES-256-GCM envelope encryption
        b64_raw = base64.b64encode(plaintext_bytes).decode("ascii")
        token = encryption.encrypt(b64_raw).encode("ascii")

        # Atomic write via temp file in same directory
        fd, tmp_name = tempfile.mkstemp(prefix=".upload_", dir=str(dest.parent))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(token)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, dest)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        return key

    def get_decrypted(self, storage_key: str) -> bytes:
        import base64

        src = self._safe_path(storage_key)
        if not src.exists():
            raise FileNotFoundError("Stored document payload not found")
        token = src.read_bytes().decode("ascii")
        b64_raw = encryption.decrypt(token)
        return base64.b64decode(b64_raw, validate=True)

    def delete(self, storage_key: str) -> bool:
        try:
            target = self._safe_path(storage_key)
        except ValueError:
            log.warning("Refused to delete invalid storage key")
            return False
        if not target.exists():
            return False
        try:
            size = target.stat().st_size
            if size > 0 and size <= 16 * 1024 * 1024:
                with open(target, "r+b") as fh:
                    fh.write(b"\x00" * size)
                    fh.flush()
                    os.fsync(fh.fileno())
        except OSError:
            pass
        try:
            target.unlink()
            return True
        except OSError:
            return False


def get_document_storage() -> EncryptedLocalStorage:
    return EncryptedLocalStorage()
