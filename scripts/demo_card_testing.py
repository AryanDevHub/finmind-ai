"""Live demo: simulates a card-testing attack and shows fraud alerts arriving over the WebSocket.

    pip install websockets httpx
    python scripts/demo_card_testing.py <username> <password> [--base http://127.0.0.1:8000]

Start the backend first (uvicorn backend.main:app --port 8000) and make sure Redis is running.
Keep the dashboard open in the browser to see the toasts appear at the same time.
"""
import argparse
import asyncio
import json

import httpx
import websockets


async def listen(base: str, token: str, stop: asyncio.Event) -> None:
    async with httpx.AsyncClient(base_url=base) as c:
        r = await c.post("/ws/ticket", headers={"Authorization": f"Bearer {token}"})
        r.raise_for_status()
        ticket = r.json()["ticket"]
    url = base.replace("http", "ws", 1) + f"/ws/alerts?ticket={ticket}"
    async with websockets.connect(url) as ws:
        print("[ws] connected")
        while not stop.is_set():
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=0.5)
            except asyncio.TimeoutError:
                continue
            m = json.loads(raw)
            if m.get("type") == "fraud_alert":
                print(f"[ws] ALERT {m['risk_level']:<8} {m['fraud_score']:5.1f}%  "
                      f"Rs {m['amount']:>9}  {m['description']}")
            elif m.get("type") == "hello":
                print(f"[ws] hello (backlog: {len(m.get('backlog', []))})")


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("username")
    p.add_argument("password")
    p.add_argument("--base", default="http://127.0.0.1:8000")
    a = p.parse_args()

    async with httpx.AsyncClient(base_url=a.base, timeout=20) as c:
        r = await c.post("/auth/login", data={"username": a.username, "password": a.password})
        if r.status_code != 200:
            raise SystemExit(f"login failed: {r.status_code} {r.text}")
        token = r.json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}

        stop = asyncio.Event()
        listener = asyncio.create_task(listen(a.base, token, stop))
        await asyncio.sleep(1.5)

        print("\n--- phase 1: normal purchase ---")
        steps = [("Grocery store", 450)]
        # phase 2: card-testing burst (many tiny charges in seconds), then a big cash-out
        steps += [(f"Unknown merchant test #{i}", 1 + i) for i in range(1, 9)]
        steps += [("Overseas electronics cash-out", 95000)]
        for desc, amt in steps:
            if desc.startswith("Unknown merchant test #1"):
                print("\n--- phase 2: card-testing burst ---")
            if desc.startswith("Overseas"):
                print("\n--- phase 3: large cash-out ---")
            r = await c.post("/transaction/add", headers=h, json={
                "description": desc, "amount": amt, "category": "Shopping",
                "transaction_type": "expense"})
            d = r.json()
            print(f"[api] {desc:<32} Rs {amt:>6}  -> {d.get('risk_level')} {d.get('fraud_score')}%")
            await asyncio.sleep(0.4)

        await asyncio.sleep(2)
        stop.set()
        await listener


if __name__ == "__main__":
    asyncio.run(main())