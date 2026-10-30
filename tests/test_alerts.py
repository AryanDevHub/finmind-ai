import json

import pytest

from backend.alerts import MAX_SOCKETS_PER_USER, RECENT_PREFIX, AlertHub, publish_alert

pytestmark = pytest.mark.asyncio
EXPENSE = {"description": "Probe", "amount": "35", "category": "Shopping", "transaction_type": "expense"}


class FakeWS:
    def __init__(self, fail=False): self.sent, self.fail = [], fail
    async def accept(self): pass
    async def send_text(self, d):
        if self.fail: raise RuntimeError("gone")
        self.sent.append(d)
    async def close(self, code=1000): self.code = code


async def test_fanout_is_per_user_and_drops_dead_sockets():
    hub = AlertHub(None)
    a, dead, b = FakeWS(), FakeWS(fail=True), FakeWS()
    for uid, ws in (("u1", a), ("u1", dead), ("u2", b)):
        assert await hub.connect(uid, ws)
    await hub._fanout("u1", '{"x":1}')
    assert a.sent == ['{"x":1}'] and b.sent == [] and dead not in hub._conns["u1"]


async def test_socket_cap_per_user():
    hub = AlertHub(None)
    for _ in range(MAX_SOCKETS_PER_USER):
        assert await hub.connect("u", FakeWS())
    assert not await hub.connect("u", FakeWS())


async def test_ticket_is_single_use(alice, app):
    t = (await alice.client.post("/ws/ticket", headers=alice.h)).json()["ticket"]
    assert await app.state.redis.getdel(f"ws_ticket:{t}") == alice.id
    assert await app.state.redis.getdel(f"ws_ticket:{t}") is None
    assert (await alice.client.post("/ws/ticket")).status_code == 401      # needs a bearer token


async def test_flagged_expense_publishes_alert_and_backlog(alice, scorer, app):
    scorer.level, scorer.probability = "CRITICAL", 0.9
    await alice.client.post("/transaction/add", headers=alice.h, json=EXPENSE)
    items = await app.state.redis.lrange(f"{RECENT_PREFIX}{alice.id}", 0, -1)
    assert json.loads(items[0])["risk_level"] == "CRITICAL"


async def test_low_risk_expense_publishes_nothing(alice, scorer, app):
    await alice.client.post("/transaction/add", headers=alice.h, json=EXPENSE)
    assert await app.state.redis.lrange(f"{RECENT_PREFIX}{alice.id}", 0, -1) == []