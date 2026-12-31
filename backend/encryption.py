"""encryption.py — versioned envelope encryption (AES-256-GCM) for sensitive data at rest.

Key separation & rotation:
  * Prefer dedicated `ENCRYPTION_KEY` (decoupled from JWT `SECRET_KEY`).
  * New ciphertexts written with `ENCRYPTION_KEY` carry version prefix `v2:<kid>:<base64>`.
  * Legacy unversioned ciphertexts (derived from `SECRET_KEY` via HKDF-SHA256) remain readable
    for backward compatibility, and `PREVIOUS_ENCRYPTION_KEYS` enables zero-downtime rotation.
  * Each encryption uses a random 96-bit nonce and 128-bit authentication tag.
"""
from __future__ import annotations

import base64
import logging
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from backend.settings import get_settings

log = logging.getLogger("finmind.crypto")
_V2_PREFIX = "v2:"


def _hkdf_key(master: str, *, salt: bytes, info: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=info,
    ).derive(master.encode("utf-8"))


def _legacy_key() -> bytes:
    """Backward-compatible key derived from SECRET_KEY (used only if ENCRYPTION_KEY unset or decrypting v1)."""
    return _hkdf_key(get_settings().secret_key, salt=b"finmind-envelope-v1", info=b"data-encryption-key")


def _active_key() -> tuple[str | None, bytes]:
    s = get_settings()
    if s.encryption_key:
        if s.environment == "prod" and s.encryption_key == s.secret_key:
            raise RuntimeError("ENCRYPTION_KEY must be distinct from JWT SECRET_KEY in production.")
        return s.encryption_key_id, _hkdf_key(
            s.encryption_key,
            salt=f"finmind-envelope-v2:{s.encryption_key_id}".encode("utf-8"),
            info=b"data-encryption-key-v2",
        )
    if s.environment == "prod":
        raise RuntimeError("ENCRYPTION_KEY is required in production; refusing to fall back to SECRET_KEY.")
    return None, _legacy_key()


def _key_for_kid(kid: str) -> bytes | None:
    s = get_settings()
    if s.encryption_key and kid == s.encryption_key_id:
        return _hkdf_key(
            s.encryption_key,
            salt=f"finmind-envelope-v2:{kid}".encode("utf-8"),
            info=b"data-encryption-key-v2",
        )
    prev = s.previous_encryption_key_map.get(kid)
    if prev:
        return _hkdf_key(
            prev,
            salt=f"finmind-envelope-v2:{kid}".encode("utf-8"),
            info=b"data-encryption-key-v2",
        )
    return None


def _decrypt_raw(b64_payload: str, key: bytes) -> str:
    try:
        payload = base64.b64decode(b64_payload, validate=True)
    except Exception as e:
        raise ValueError("Invalid base64 encoding") from e
    if len(payload) < 28:  # 12-byte nonce + 16-byte tag
        raise ValueError("Invalid ciphertext: payload too short")
    nonce, ciphertext = payload[:12], payload[12:]
    try:
        plaintext_bytes = AESGCM(key).decrypt(nonce, ciphertext, None)
        return plaintext_bytes.decode("utf-8")
    except Exception as e:
        raise ValueError("Decryption failed: corrupted or tampered ciphertext") from e


def encrypt(plaintext: str) -> str:
    """AES-256-GCM encrypt. Emits `v2:<kid>:<b64>` when ENCRYPTION_KEY is configured."""
    if not isinstance(plaintext, str):
        raise TypeError("Plaintext must be a string")

    kid, key = _active_key()
    nonce = os.urandom(12)  # 96-bit random nonce
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
    b64 = base64.b64encode(nonce + ciphertext).decode("ascii")
    if kid is not None:
        return f"{_V2_PREFIX}{kid}:{b64}"
    return b64


def decrypt(token: str) -> str:
    """Decrypt v2:<kid>:<b64> or legacy unversioned v1 <b64>. Raises ValueError on tampering."""
    if not isinstance(token, str) or not token:
        raise ValueError("Token must be a non-empty string")

    if token.startswith(_V2_PREFIX):
        parts = token.split(":", 2)
        if len(parts) != 3 or not parts[1] or not parts[2]:
            raise ValueError("Malformed versioned ciphertext")
        kid, b64_payload = parts[1], parts[2]
        key = _key_for_kid(kid)
        if key is None:
            raise ValueError(f"Unknown encryption key id: {kid}")
        return _decrypt_raw(b64_payload, key)

    return _decrypt_raw(token, _legacy_key())


def encrypt_if_present(value: str | None) -> str | None:
    if value is None:
        return None
    return encrypt(value)


def decrypt_if_present(value: str | None) -> str | None:
    if value is None:
        return None
    return decrypt(value)
