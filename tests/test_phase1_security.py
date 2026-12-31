"""Phase 1 unit tests: RBAC, CSRF, key separation, webhook replay, redaction, money, error envelope & headers."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from redis.exceptions import RedisError

from backend import auth, encryption
from backend.database import get_session
from backend.logging_util import redact_sensitive, sanitize_request_id
from backend.main import _event_too_old, app
from backend.money import (
    financial_year_bounds,
    from_paise,
    indian_financial_year,
    round_rupee,
    to_paise,
)
from backend.settings import Settings


class _FakeRedis:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    async def exists(self, _key: str) -> int:
        if self.fail:
            raise RedisError("down")
        return 0

    def pipeline(self, transaction: bool = False):
        if self.fail:
            raise RedisError("down")
        return MagicMock()


class _FakePipelineFail:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    def incr(self, _k: str) -> None:
        return None

    def expire(self, _k: str, _t: int, nx: bool = False) -> None:
        return None

    async def execute(self):
        raise RedisError("redis down")


class _AdminSession:
    def __init__(self, role: str = "admin", active: bool = True) -> None:
        self._role = role
        self._active = active

    def add(self, _obj: object) -> None:
        return None

    async def execute(self, *args, **kwargs):
        m = MagicMock()
        m.one_or_none.return_value = SimpleNamespace(role=self._role, is_active=self._active)
        return m

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None


# ── Money & Indian FY conventions ─────────────────────────────────────────
def test_money_paise_and_rounding_half_up() -> None:
    assert to_paise("1234.56") == 123456
    assert to_paise(Decimal("10.005")) == 1001  # ROUND_HALF_UP
    assert from_paise(123456) == Decimal("1234.56")
    assert round_rupee(Decimal("100.5")) == Decimal("101")
    with pytest.raises(ValueError):
        to_paise("NaN")
    with pytest.raises(ValueError):
        to_paise(True)  # type: ignore[arg-type]


def test_indian_financial_year_boundaries() -> None:
    assert indian_financial_year(date(2026, 3, 31)) == "FY 2025-26"
    assert indian_financial_year(date(2026, 4, 1)) == "FY 2026-27"
    assert financial_year_bounds("FY 2025-26") == (date(2025, 4, 1), date(2026, 3, 31))
    with pytest.raises(ValueError):
        financial_year_bounds("FY 2025-27")


# ── Encryption key separation & rotation ──────────────────────────────────
def test_encryption_v2_roundtrip_legacy_and_rotation() -> None:
    s1 = Settings(
        secret_key="j" * 40,
        encryption_key="e" * 40,
        encryption_key_id="k1",
        environment="test",
    )
    with patch("backend.encryption.get_settings", return_value=s1):
        ct_v2 = encryption.encrypt("consent-artifact-123")
        assert ct_v2.startswith("v2:k1:")
        assert encryption.decrypt(ct_v2) == "consent-artifact-123"

        # Tampered ciphertext must fail
        tampered = ct_v2[:-2] + ("AA" if not ct_v2.endswith("AA") else "BB")
        with pytest.raises(ValueError):
            encryption.decrypt(tampered)

    # Rotate active key to k2 while keeping k1 in PREVIOUS_ENCRYPTION_KEYS
    s2 = Settings(
        secret_key="x" * 40,  # JWT secret also rotated!
        encryption_key="n" * 40,
        encryption_key_id="k2",
        previous_encryption_keys=f"k1:{'e' * 40}",
        environment="test",
    )
    with patch("backend.encryption.get_settings", return_value=s2):
        assert encryption.decrypt(ct_v2) == "consent-artifact-123"
        ct_new = encryption.encrypt("new-secret")
        assert ct_new.startswith("v2:k2:")
        assert encryption.decrypt(ct_new) == "new-secret"

    # Legacy unversioned v1 ciphertext derived from SECRET_KEY remains readable
    s_legacy = Settings(secret_key="l" * 40, encryption_key=None, environment="test")
    with patch("backend.encryption.get_settings", return_value=s_legacy):
        ct_v1 = encryption.encrypt("legacy-payload")
        assert not ct_v1.startswith("v2:")
        assert encryption.decrypt(ct_v1) == "legacy-payload"

    # Unknown key ID fails safely
    with patch("backend.encryption.get_settings", return_value=s1):
        with pytest.raises(ValueError, match="Unknown encryption key id"):
            encryption.decrypt("v2:missing-kid:" + ct_v2.split(":", 2)[2])

    # Production MUST fail closed if ENCRYPTION_KEY is missing or equals SECRET_KEY
    with pytest.raises(ValueError, match="ENCRYPTION_KEY"):
        Settings(secret_key="p" * 40, encryption_key=None, environment="prod")
    with pytest.raises(ValueError, match="differ"):
        Settings(secret_key="p" * 40, encryption_key="p" * 40, environment="prod")
    prod_missing = SimpleNamespace(
        environment="prod", encryption_key=None, encryption_key_id="k1",
        secret_key="p" * 40, previous_encryption_key_map={},
    )
    with patch("backend.encryption.get_settings", return_value=prod_missing):
        with pytest.raises(RuntimeError, match="ENCRYPTION_KEY is required"):
            encryption.encrypt("must-not-fallback")


# ── Logging redaction & request ID sanitization ───────────────────────────
def test_redaction_and_request_id_sanitization() -> None:
    raw = (
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abcdef123456.xyz987654321 "
        "postgresql://finmind:mysecretpw@db:5432/finmind PAN=ABCDE1234F "
        "Aadhaar=2345 6789 0123 Card=4111-2222-3333-4444"
    )
    scrubbed = redact_sensitive(raw)
    for forbidden in ("eyJhbGciOiJIUzI1NiJ9", "mysecretpw", "ABCDE1234F", "2345 6789 0123", "4111-2222-3333-4444"):
        assert forbidden not in scrubbed
    assert sanitize_request_id("req_abc-123.4") == "req_abc-123.4"
    assert sanitize_request_id("bad\nheader") is None


# ── SSRF URL guard in settings ────────────────────────────────────────────
def test_settings_blocks_metadata_and_http_in_prod() -> None:
    with pytest.raises(ValueError, match="metadata"):
        Settings(secret_key="s" * 40, aa_base_url="http://169.254.169.254/latest/meta-data")
    with pytest.raises(ValueError, match="https"):
        Settings(secret_key="s" * 40, environment="prod", aa_base_url="http://sandbox.setu.co/api")


# ── Webhook replay protection ─────────────────────────────────────────────
def test_webhook_replay_fails_closed_in_prod() -> None:
    prod = SimpleNamespace(environment="prod")
    dev = SimpleNamespace(environment="dev")
    stale = (datetime.now(timezone.utc) - timedelta(seconds=600)).isoformat()
    future = (datetime.now(timezone.utc) + timedelta(seconds=120)).isoformat()
    fresh = datetime.now(timezone.utc).isoformat()

    with patch("backend.main.get_settings", return_value=prod):
        assert _event_too_old({}) is True
        assert _event_too_old({"timestamp": "not-a-date"}) is True
        assert _event_too_old({"timestamp": stale}) is True
        assert _event_too_old({"timestamp": future}) is True
        assert _event_too_old({"timestamp": fresh}) is False

    with patch("backend.main.get_settings", return_value=dev):
        assert _event_too_old({}) is False
        assert _event_too_old({"timestamp": "not-a-date"}) is True
        assert _event_too_old({"timestamp": stale}) is True


# ── Security headers, request ID, error envelope, CSRF, DE boundary ───────
@pytest.mark.asyncio
async def test_security_headers_and_error_envelope() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/health", headers={"X-Request-ID": "trace-001"})
        assert r.status_code == 200
        assert r.headers["X-Request-ID"] == "trace-001"
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "DENY"
        assert r.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "camera=()" in r.headers["Permissions-Policy"]

        r_401 = await client.get("/transactions/me")
        assert r_401.status_code == 401
        body = r_401.json()
        assert body["error_code"] == "unauthorized"
        assert "request_id" in body and body["request_id"] == r_401.headers["X-Request-ID"]


@pytest.mark.asyncio
async def test_csrf_blocks_cross_origin_cookie_refresh() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post(
            "/auth/refresh",
            headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
        )
        assert r.status_code == 403
        assert r.json()["error_code"] == "forbidden"


@pytest.mark.asyncio
async def test_de_execution_boundary_returns_503_when_disabled() -> None:
    fake_redis = _FakeRedis()
    prev_redis = getattr(app.state, "redis", None)
    had_redis = hasattr(app.state, "redis")
    app.state.redis = fake_redis

    async def _override_session():
        yield _AdminSession(role="admin", active=True)

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[auth.get_redis] = lambda: fake_redis
    try:
        token, _ = auth.create_access_token(uuid.uuid4(), role="admin")
        transport = httpx.ASGITransport(app=app)
        disabled = SimpleNamespace(de_execution_enabled=False, environment="dev")
        with patch("backend.de_router.get_settings", return_value=disabled):
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                r = await client.post(
                    "/api/data-engineering/pipeline/run",
                    json={"source": "synthetic", "num_records": 500},
                    headers={"Authorization": f"Bearer {token}"},
                )
                assert r.status_code == 503
                assert r.json()["error_code"] == "service_unavailable"
    finally:
        app.dependency_overrides.clear()
        if had_redis:
            app.state.redis = prev_redis
        elif hasattr(app.state, "redis"):
            delattr(app.state, "redis")


@pytest.mark.asyncio
async def test_de_rate_limiter_fails_closed_on_redis_outage() -> None:
    class _RedisFailPipe:
        async def exists(self, _k: str) -> int:
            return 0

        def pipeline(self, transaction: bool = False):
            return _FakePipelineFail()

    fake_redis = _RedisFailPipe()
    prev_redis = getattr(app.state, "redis", None)
    had_redis = hasattr(app.state, "redis")
    app.state.redis = fake_redis

    async def _override_session():
        yield _AdminSession(role="admin", active=True)

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[auth.get_redis] = lambda: fake_redis
    try:
        token, _ = auth.create_access_token(uuid.uuid4(), role="admin")
        transport = httpx.ASGITransport(app=app)
        with patch("backend.de_router._ensure_de_execution_available", return_value=None):
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                r = await client.post(
                    "/api/data-engineering/pipeline/run",
                    json={"source": "synthetic", "num_records": 500},
                    headers={"Authorization": f"Bearer {token}"},
                )
                assert r.status_code == 503
    finally:
        app.dependency_overrides.clear()
        if had_redis:
            app.state.redis = prev_redis
        elif hasattr(app.state, "redis"):
            delattr(app.state, "redis")


@pytest.mark.asyncio
async def test_admin_demotion_in_db_overrides_stale_admin_jwt() -> None:
    """Two-state RBAC check: even if JWT claims role='admin', DB role='user' denies access immediately."""
    fake_redis = _FakeRedis()
    prev_redis = getattr(app.state, "redis", None)
    had_redis = hasattr(app.state, "redis")
    app.state.redis = fake_redis

    async def _override_session():
        yield _AdminSession(role="user", active=True)

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[auth.get_redis] = lambda: fake_redis
    try:
        stale_admin_token, _ = auth.create_access_token(uuid.uuid4(), role="admin")
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get(
                "/api/data-engineering/overview",
                headers={"Authorization": f"Bearer {stale_admin_token}"},
            )
            assert r.status_code == 403
    finally:
        app.dependency_overrides.clear()
        if had_redis:
            app.state.redis = prev_redis
        elif hasattr(app.state, "redis"):
            delattr(app.state, "redis")
