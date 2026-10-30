
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from fastapi import WebSocket
from redis.asyncio import Redis
from redis.exceptions import RedisError

log = logging.getLogger("finmind.alerts")

CHANNEL_PREFIX = "alerts:"
CTL_PREFIX = "alerts_ctl:"          # control channel: "close" kicks a user's sockets (logout)
RECENT_PREFIX = "alerts_recent:"
RECENT_MAX = 20
RECENT_TTL = 7 * 86400
MAX_SOCKETS_PER_USER = 5
SEND_TIMEOUT = 5.0

_FACTOR_LABELS = {
    "amount": "Transaction amount", "hour": "Hour of day", "day_of_week": "Day of week",
    "tx_count_5m": "Transactions in last 5 minutes", "tx_sum_24h": "Spend in last 24 hours",
    "amount_to_avg_ratio": "Amount vs your usual spend",
}


def factor_label(feature: str, value: float = 1.0) -> str:
    """Moved here from main.py so Celery tasks can use it without importing the FastAPI app."""
    if feature.startswith("cat_"):
        return f"Category is {feature[4:]}" if value >= 0.5 else f"Category is not {feature[4:]}"
    return _FACTOR_LABELS.get(feature, feature)


def alert_payload(*, tx_id: Any, description: str, amount: Any, category: str, risk_level: str,
                  fraud_score: float, factors: list[dict[str, Any]], source: str,
                  occurred_at: datetime) -> dict[str, Any]:
    return {
        "type": "fraud_alert", "id": str(tx_id), "description": description, "amount": float(amount),
        "category": category, "risk_level": risk_level, "fraud_score": fraud_score, "source": source,
        "factors": [{"label": f["label"], "contribution": f["contribution"], "direction": f["direction"]}
                    for f in factors[:3]],
        "occurred_at": occurred_at.isoformat(),
    }


async def publish_alert(redis: Redis, user_id: uuid.UUID | str, payload: dict[str, Any]) -> None:
    """Best effort: an alert failing to publish must never fail the transaction."""
    data = json.dumps(payload)
    try:
        async with redis.pipeline(transaction=False) as p:
            p.publish(f"{CHANNEL_PREFIX}{user_id}", data)
            p.lpush(f"{RECENT_PREFIX}{user_id}", data)
            p.ltrim(f"{RECENT_PREFIX}{user_id}", 0, RECENT_MAX - 1)
            p.expire(f"{RECENT_PREFIX}{user_id}", RECENT_TTL)
            await p.execute()
    except (RedisError, OSError):
        log.warning("could not publish alert for user %s", user_id)


def publish_alert_sync(r: Any, user_id: uuid.UUID | str, payload: dict[str, Any]) -> None:
    """Same thing for Celery tasks (sync redis client)."""
    data = json.dumps(payload)
    try:
        pipe = r.pipeline(transaction=False)
        pipe.publish(f"{CHANNEL_PREFIX}{user_id}", data)
        pipe.lpush(f"{RECENT_PREFIX}{user_id}", data)
        pipe.ltrim(f"{RECENT_PREFIX}{user_id}", 0, RECENT_MAX - 1)
        pipe.expire(f"{RECENT_PREFIX}{user_id}", RECENT_TTL)
        pipe.execute()
    except (RedisError, OSError):
        log.warning("could not publish alert for user %s", user_id)


class AlertHub:
    def __init__(self, redis: Redis | None) -> None:
        self._redis = redis
        self._conns: dict[str, set[WebSocket]] = defaultdict(set)
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="alert-hub")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass

    async def connect(self, user_id: str, ws: WebSocket) -> bool:
        if len(self._conns.get(user_id, ())) >= MAX_SOCKETS_PER_USER:
            return False
        await ws.accept()
        self._conns[user_id].add(ws)
        return True

    def disconnect(self, user_id: str, ws: WebSocket) -> None:
        conns = self._conns.get(user_id)
        if conns is not None:
            conns.discard(ws)
            if not conns:
                self._conns.pop(user_id, None)

    async def close_user(self, user_id: str) -> None:
        for ws in list(self._conns.pop(user_id, ())):
            try:
                await ws.close(code=4401)
            except Exception:
                pass

    async def _fanout(self, user_id: str, data: str) -> None:
        sockets = list(self._conns.get(user_id, ()))

        async def one(ws: WebSocket) -> None:
            try:  # timeout: one slow client must not stall everyone else
                await asyncio.wait_for(ws.send_text(data), SEND_TIMEOUT)
            except Exception:
                self.disconnect(user_id, ws)

        if sockets:
            await asyncio.gather(*(one(ws) for ws in sockets))

    async def _run(self) -> None:
        assert self._redis is not None
        while True:
            pubsub = self._redis.pubsub()
            try:
                await pubsub.psubscribe(f"{CHANNEL_PREFIX}*", f"{CTL_PREFIX}*")
                async for msg in pubsub.listen():
                    if msg["type"] != "pmessage":
                        continue
                    channel, data = msg["channel"], msg["data"]
                    if channel.startswith(CTL_PREFIX):
                        await self.close_user(channel[len(CTL_PREFIX):])
                    else:
                        await self._fanout(channel[len(CHANNEL_PREFIX):], data)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("alert subscriber crashed; reconnecting in 2s")
                await asyncio.sleep(2)
            finally:
                try:
                    await pubsub.aclose()
                except Exception:
                    pass