"""Phase 3 API contract, auth, FY review-gate & export tests (no live PG required)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid
from unittest.mock import AsyncMock

import httpx
import pytest

from backend.auth import CurrentUser, get_current_user
from backend.database import get_session
from backend.main import app


def _override_user(user_id: uuid.UUID) -> None:
    async def _u() -> CurrentUser:
        return CurrentUser(id=user_id, jti="j", expires_at=datetime.now(timezone.utc) + timedelta(minutes=15), role="user")

    async def _s():
        yield AsyncMock()

    app.dependency_overrides[get_current_user] = _u
    app.dependency_overrides[get_session] = _s


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    app.dependency_overrides.clear()


async def test_financial_endpoints_require_auth() -> None:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        for path in ("/api/financial/tax/capabilities", "/api/financial/tax/periods", "/api/financial/profile"):
            assert (await client.get(path)).status_code == 401
        assert (
            await client.post("/api/financial/tax/compare", json={"profile": {"financial_year": "FY 2025-26"}})
        ).status_code == 401


async def test_financial_tax_api_end_to_end_contract() -> None:
    _override_user(uuid.uuid4())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        caps = await client.get("/api/financial/tax/capabilities")
        assert caps.status_code == 200
        assert any(c["status"] == "UNSUPPORTED" for c in caps.json()["capabilities"])

        periods = await client.get("/api/financial/tax/periods")
        assert periods.status_code == 200
        assert periods.json()["default_financial_year"] == "FY 2025-26"

        # Calculate exact ₹12.75L FY 2025-26 New Regime -> ₹0 tax
        calc = await client.post(
            "/api/financial/tax/calculate",
            json={"profile": {"financial_year": "FY 2025-26", "gross_salary": "1275000"}, "regime": "new"},
        )
        assert calc.status_code == 200
        assert calc.json()["total_tax_liability"] == "0"

        # FY 2026-27 blocked with 409 unless allow_requires_review=true
        blocked = await client.post(
            "/api/financial/tax/compare",
            json={"profile": {"financial_year": "FY 2026-27", "gross_salary": "1200000"}},
        )
        assert blocked.status_code == 409

        # Knowledge search & 404 lookup
        kb = await client.post(
            "/api/financial/tax/knowledge/search",
            json={"query": "87A rebate 12 lakh", "financial_year": "FY 2025-26"},
        )
        assert kb.status_code == 200
        assert kb.json()["domain"] == "public_tax_knowledge"
        assert kb.json()["hits"][0]["doc_id"] == "kb-87a-fy2526"
        assert (await client.get("/api/financial/tax/knowledge/nonexistent-id")).status_code == 404

        # Simulate scenario
        sim = await client.post(
            "/api/financial/tax/simulate",
            json={
                "profile": {"financial_year": "FY 2025-26", "gross_salary": "1800000"},
                "baseline_regime": "new",
                "change": {"label": "Test Old 80C", "regime": "old", "deduction_80c_set": "150000"},
            },
        )
        assert sim.status_code == 200
        assert sim.json()["mutates_profile"] is False

        # Export CSV & JSON audit packs
        exp_csv = await client.post(
            "/api/financial/tax/audit-pack",
            json={"profile": {"financial_year": "FY 2025-26", "gross_salary": "1500000"}, "format": "csv"},
        )
        assert exp_csv.status_code == 200
        assert "NOT_AN_OFFICIAL_RETURN" in exp_csv.text

        exp_json = await client.post(
            "/api/financial/tax/audit-pack",
            json={"profile": {"financial_year": "FY 2025-26", "gross_salary": "1500000"}, "format": "json"},
        )
        assert exp_json.status_code == 200
        assert exp_json.json()["financial_year"] == "FY 2025-26"
