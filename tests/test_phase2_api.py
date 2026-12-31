"""Phase 2 FastAPI /api/documents/* endpoint tests (auth, upload gate, validation, tenant isolation)."""
from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest

from backend import auth
from backend.database import get_session
from backend.main import app


class _FakeRedis:
    async def exists(self, _k: str) -> int:
        return 0

    def pipeline(self, transaction: bool = False):
        class _P:
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return None
            def incr(self, _k): pass
            def expire(self, _k, _t, nx=False): pass
            async def execute(self): return [1, 1]
        return _P()


class _FakeSession:
    async def execute(self, *a, **kw):
        m = MagicMock()
        m.scalar_one_or_none.return_value = None
        m.scalars.return_value.all.return_value = []
        m.all.return_value = []
        return m

    async def commit(self):
        return None


@pytest.fixture()
def doc_client():
    r = _FakeRedis()
    prev_redis = getattr(app.state, "redis", None)
    had_redis = hasattr(app.state, "redis")
    app.state.redis = r

    async def _sess():
        yield _FakeSession()

    app.dependency_overrides[get_session] = _sess
    app.dependency_overrides[auth.get_redis] = lambda: r
    yield
    app.dependency_overrides.clear()
    if had_redis:
        app.state.redis = prev_redis
    elif hasattr(app.state, "redis"):
        delattr(app.state, "redis")


@pytest.mark.asyncio
async def test_documents_endpoints_require_auth(doc_client) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/api/documents")).status_code == 401
        assert (await client.get("/api/documents/config")).status_code == 401
        assert (await client.post("/api/documents/retrieve", json={"query": "salary"})).status_code == 401
        assert (await client.delete(f"/api/documents/{uuid.uuid4()}")).status_code == 401


@pytest.mark.asyncio
async def test_real_uploads_return_503_when_disabled(doc_client) -> None:
    token, _ = auth.create_access_token(uuid.uuid4())
    transport = httpx.ASGITransport(app=app)
    cfg = SimpleNamespace(
        docs_real_uploads_enabled=False,
        document_ocr_backend="none",
        document_external_llm_enabled=False,
    )
    with patch("backend.documents.router.get_settings", return_value=cfg):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r_cfg = await client.get("/api/documents/config", headers={"Authorization": f"Bearer {token}"})
            assert r_cfg.status_code == 200
            assert r_cfg.json()["real_uploads_enabled"] is False
            assert r_cfg.json()["external_llm_enabled"] is False

            r_up = await client.post(
                "/api/documents/upload",
                headers={"Authorization": f"Bearer {token}"},
                files={"file": ("test.txt", b"hello", "text/plain")},
            )
            assert r_up.status_code == 503


@pytest.mark.asyncio
async def test_cross_tenant_document_lookup_returns_404(doc_client) -> None:
    token, _ = auth.create_access_token(uuid.uuid4())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        other_id = uuid.uuid4()
        h = {"Authorization": f"Bearer {token}"}
        assert (await client.get(f"/api/documents/{other_id}", headers=h)).status_code == 404
        assert (await client.get(f"/api/documents/{other_id}/status", headers=h)).status_code == 404
        assert (await client.delete(f"/api/documents/{other_id}", headers=h)).status_code == 404
        assert (await client.post(f"/api/documents/{other_id}/reprocess", headers=h)).status_code == 404
        assert (await client.post(f"/api/documents/{other_id}/cancel", headers=h)).status_code == 404
