"""settings.py — typed, validated configuration. Fails fast at startup if misconfigured."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# database.py reads DATABASE_URL straight from os.environ, so load .env into it too.
load_dotenv()

REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Literal["dev", "test", "prod"] = "dev"

    # Auth. No default on purpose: a published default key lets anyone forge tokens.
    secret_key: str = Field(min_length=32, description="JWT signing key")
    # Encryption at rest (decoupled from JWT SECRET_KEY). Optional outside prod for smooth migration.
    encryption_key: str | None = Field(
        default=None,
        min_length=32,
        description="Dedicated AES-256-GCM master key (independent of JWT SECRET_KEY)",
    )
    encryption_key_id: str = Field(default="k1", pattern=r"^[A-Za-z0-9_-]{1,16}$")
    previous_encryption_keys: str = Field(
        default="",
        description="Comma-separated 'kid:key' entries accepted during encryption key rotation",
    )
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_minutes: int = Field(15, ge=1, le=60)
    refresh_token_days: int = Field(7, ge=1, le=60)
    cookie_secure: bool = True            # set COOKIE_SECURE=false only for plain-HTTP local dev
    cookie_domain: str | None = None
    csrf_enforce_cookie_origin: bool = True
    login_max_attempts: int = Field(8, ge=1)
    login_window_seconds: int = Field(900, ge=60)

    # Web
    cors_origins: str = ""                # comma-separated explicit origins
    app_timezone: str = "Asia/Kolkata"    # used for hour-of-day features and month boundaries
    currency_code: str = "INR"

    # Execution boundary: lean API/worker images do NOT ship PySpark/data_engineering.
    de_execution_enabled: bool = False

    # Phase 2 Document Intelligence & Evidence Vault controls
    documents_storage_dir: str = "var/encrypted_docs"
    docs_real_uploads_enabled: bool = False   # Keep disabled in public deployments until Phase 1.1 CI clears
    document_ocr_backend: Literal["none", "tesseract", "paddleocr", "docling"] = "none"
    document_require_mature_pdf_parser: bool = False  # True in prod to forbid synthetic fallback parser
    document_external_llm_enabled: bool = False  # Never send raw financial docs to Groq/external LLMs by default

    # Phase 4 Unified Agent safety gate (fail-closed until live PG/Redis/finmind_agent_ro pass CI)
    agent_v2_private_data_enabled: bool = False

    # Infra
    redis_url: str = "redis://localhost:6379/0"
    model_dir: Path = REPO_ROOT / "ml_models"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    # LLM (chat is disabled with a 503 if no key is configured)
    groq_api_key: str | None = None
    llm_model: str = "openai/gpt-oss-120b"   # llama-3.3-70b-versatile is Enterprise-only on Groq
    chat_rate_per_minute: int = Field(20, ge=1)

    # Account Aggregator / Bank Sync
    aa_base_url: str = "https://sandbox.setu.co/api"  # Setu AA sandbox
    aa_api_key: str | None = None
    aa_api_secret: str | None = None
    aa_webhook_secret: str | None = None

    @field_validator("cors_origins")
    @classmethod
    def _no_wildcard(cls, v: str) -> str:
        if "*" in v:
            raise ValueError("CORS_ORIGINS must list explicit origins; '*' is not allowed with credentials.")
        return v

    @field_validator("aa_base_url")
    @classmethod
    def _safe_aa_url(cls, v: str) -> str:
        parsed = urlparse(v.strip())
        if parsed.scheme not in ("https", "http") or not parsed.netloc:
            raise ValueError("AA_BASE_URL must be an absolute HTTP(S) URL.")
        host = (parsed.hostname or "").lower()
        if host in ("169.254.169.254", "metadata.google.internal", "metadata"):
            raise ValueError("AA_BASE_URL cannot target cloud metadata endpoints.")
        return v.strip().rstrip("/")

    @field_validator("app_timezone")
    @classmethod
    def _valid_tz(cls, v: str) -> str:
        ZoneInfo(v)  # raises ZoneInfoNotFoundError on typos
        return v

    @model_validator(mode="after")
    def _prod_checks(self) -> Settings:
        if self.environment == "prod":
            if not self.encryption_key:
                raise ValueError("ENCRYPTION_KEY must be set in production (independent of SECRET_KEY).")
            if self.encryption_key == self.secret_key:
                raise ValueError("ENCRYPTION_KEY must differ from JWT SECRET_KEY in production.")
            parsed = urlparse(self.aa_base_url)
            if parsed.scheme != "https":
                raise ValueError("AA_BASE_URL must use https:// in production.")
            if parsed.hostname in ("localhost", "127.0.0.1", "::1"):
                raise ValueError("AA_BASE_URL cannot target loopback hosts in production.")
        return self

    @property
    def previous_encryption_key_map(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for item in self.previous_encryption_keys.split(","):
            entry = item.strip()
            if not entry:
                continue
            if ":" not in entry:
                continue
            kid, key = entry.split(":", 1)
            if kid.strip() and len(key.strip()) >= 32:
                out[kid.strip()] = key.strip()
        return out

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.app_timezone)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]