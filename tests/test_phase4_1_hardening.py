"""Phase 4.1 targeted tests: verifier swap/percentage/overclaim checks, adaptive routing & isolated demo mode."""
from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest

from backend.agent.router import classify_and_route
from backend.agent.state import Citation
from backend.agent.verifier import verify_agent_response
from backend.main import app

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)


def test_verifier_catches_swapped_income_and_expense() -> None:
    vr = verify_agent_response(
        reply="Your income was ₹78,000 and your expense was ₹1,50,000.",
        tool_trace=[],
        tool_payloads=[{"income": "150000.00", "expense": "78000.00", "month": "2026-12"}],
        citations=[],
    )
    assert not vr.passed
    assert any("swapped" in w.lower() for w in vr.warnings)


def test_verifier_catches_unsupported_percentage_and_overclaim() -> None:
    vr = verify_agent_response(
        reply="You got a 47.8% jump and guaranteed tax savings!",
        tool_trace=[],
        tool_payloads=[{"total_spent": "1000.00", "month": "2026-12"}],
        citations=[Citation(citation_id="c1", domain="structured_db", source_id="db", title="DB")],
    )
    assert not vr.passed
    assert "47.8%" in vr.ungrounded_numbers
    assert any("guarantee" in w.lower() for w in vr.warnings)


def test_adaptive_router_blocks_fast_path_on_contextual_and_compound_prompts() -> None:
    for q in (
        "Why was my spending this month higher?",
        "Check it again",
        "Total spending this month and what about the other regime?",
        "Compare my budget status with previous result",
    ):
        d = classify_and_route(q, now=NOW)
        assert d.mode != "fast_path", f"Fast path hijacked: {q} -> {d}"


async def test_public_synthetic_demo_endpoint_isolated_and_honest() -> None:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post("/api/agent/demo/run", json={"message": "Total spending this month"})
        assert r.status_code == 200
        body = r.json()
        assert body["demo_mode"] is True
        assert "SYNTHETIC DEMO DATA ONLY" in body["demo_notice"]
        # Synthetic demo totals: 620 + 1400 + 42000 = 44,020.00
        assert "44,020.00" in body["reply"]
        assert body["live_llm_used"] is False

        # Complex prompt without GROQ_API_KEY honestly returns unavailable (never disguised as live AI!)
        r2 = await client.post("/api/agent/demo/run", json={"message": "Compare my salary prospects if I move cities"})
        assert r2.status_code == 200
        assert r2.json()["status"] == "unavailable"
        assert r2.json()["live_llm_used"] is False
