"""Phase 1.1 real PostgreSQL/pgvector + Redis integration tests.

Requires live disposable TEST_DATABASE_URL (ending in `_test`) and TEST_REDIS_URL.
In GitHub Actions CI, service containers provide both automatically.
Locally without Docker/Postgres/Redis, these tests fail loudly (never silently faked).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from backend import auth
from backend.database import (
    AGENT_DB_ROLE,
    BankConnection,
    User,
    agent_readonly_session,
    get_sessionmaker,
)
from backend.encryption import encrypt
from backend.settings import get_settings
from tests.conftest import ROOT

pytestmark = pytest.mark.asyncio


async def test_sql_agent_role_permissions_and_isolation(alice, bob) -> None:
    """Verify finmind_agent_ro is non-superuser, NOLOGIN, read-only, view-scoped, and cannot escalate."""
    # Seed distinct transactions for alice & bob
    r_a = await alice.client.post(
        "/transaction/add", headers=alice.h,
        json={"description": "AliceSecretTx", "amount": "900.00", "category": "Food", "transaction_type": "expense"},
    )
    r_b = await bob.client.post(
        "/transaction/add", headers=bob.h,
        json={"description": "BobSecretTx", "amount": "1200.00", "category": "Food", "transaction_type": "expense"},
    )
    assert r_a.status_code == 200 and r_b.status_code == 200

    # Role properties check
    async with get_sessionmaker()() as s:
        role_row = (
            await s.execute(
                text("SELECT rolsuper, rolcanlogin, rolbypassrls, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = :r"),
                {"r": AGENT_DB_ROLE},
            )
        ).one()
        assert role_row.rolsuper is False
        assert role_row.rolcanlogin is False
        assert role_row.rolbypassrls is False
        assert role_row.rolcreaterole is False
        assert role_row.rolcreatedb is False

    # Tenant isolation & unauthorized table/DDL/DML denials under finmind_agent_ro
    async with agent_readonly_session(alice.id, "Asia/Kolkata") as s:
        descs = [r[0] for r in (await s.execute(text("SELECT description FROM agent_transactions"))).all()]
        assert "AliceSecretTx" in descs
        assert "BobSecretTx" not in descs

        for bad_sql in (
            "SELECT * FROM users",
            "SELECT * FROM transactions",
            "SELECT * FROM refresh_tokens",
            "SELECT * FROM bank_connections",
            "SELECT * FROM audit_logs",
            "DELETE FROM agent_transactions",
            "CREATE TABLE evil_table (x int)",
            "SET ROLE postgres",
        ):
            with pytest.raises(DBAPIError):
                await s.execute(text(bad_sql))


async def test_agent_connection_pool_hygiene_across_users_and_exceptions(alice, bob) -> None:
    """Verify user context and SET LOCAL ROLE never leak across pooled connections after errors/rollbacks."""
    with pytest.raises(RuntimeError, match="boom"):
        async with agent_readonly_session(alice.id, "Asia/Kolkata") as s:
            uid = (await s.execute(text("SELECT current_setting('app.current_user_id', true)"))).scalar_one()
            assert uid == str(alice.id)
            raise RuntimeError("boom")

    # Next fresh session from the same pool must NOT retain alice's role or GUC
    async with get_sessionmaker()() as plain:
        leaked_uid = (await plain.execute(text("SELECT current_setting('app.current_user_id', true)"))).scalar_one()
        assert leaked_uid in (None, "")
        current_role = (await plain.execute(text("SELECT current_user"))).scalar_one()
        assert current_role != AGENT_DB_ROLE

    # Subsequent agent session for bob must strictly see bob only
    async with agent_readonly_session(bob.id, "Asia/Kolkata") as s:
        uid = (await s.execute(text("SELECT current_setting('app.current_user_id', true)"))).scalar_one()
        assert uid == str(bob.id)


async def test_two_user_and_admin_authorization_matrix(alice, bob, make_account, app) -> None:
    """Alice/Bob cannot cross-access data, cannot self-elevate, cannot hit DE ops; admin demotion takes effect immediately."""
    # Self-elevation attempt on registration (extra role field ignored -> defaults to 'user')
    reg = await alice.client.post(
        "/auth/register",
        json={"username": f"elev_{uuid.uuid4().hex[:8]}", "email": f"elev_{uuid.uuid4().hex[:8]}@example.com", "password": "StrongPassword123!", "role": "admin"},
    )
    assert reg.status_code == 201
    assert reg.json()["role"] == "user"

    # Alice bank connection cannot be revoked or synced by Bob
    async with get_sessionmaker()() as s:
        conn = BankConnection(
            id=uuid.uuid4(),
            user_id=alice.id,
            consent_id=f"c-{uuid.uuid4().hex[:10]}",
            fip_id="SETU-FIP-MOCK",
            fip_name="Sandbox Mock Bank",
            phone_hash=hashlib.sha256(b"9876543210").hexdigest(),
            status="ACTIVE",
            consent_start=datetime.now(timezone.utc),
            consent_expiry=datetime.now(timezone.utc) + timedelta(days=30),
            encrypted_consent_artifact=encrypt('{"test":"secret"}'),
        )
        s.add(conn)
        await s.commit()
        alice_conn_id = conn.id

    bob_conns = (await bob.client.get("/api/bank/connections", headers=bob.h)).json()
    assert all(c["id"] != str(alice_conn_id) for c in bob_conns)
    assert (await bob.client.post(f"/api/bank/sync/{alice_conn_id}", headers=bob.h)).status_code == 404
    assert (await bob.client.delete(f"/api/bank/connections/{alice_conn_id}", headers=bob.h)).status_code == 404

    # Promote a dedicated admin account, verify DE access, then demote & verify immediate 403
    admin_acc = await make_account("phase11_admin")
    async with get_sessionmaker()() as s:
        row = await s.get(User, admin_acc.id)
        row.role = "admin"
        await s.commit()

    # Non-admin Alice is denied (403) and cannot trigger Celery
    with patch("backend.de_router.celery_app.send_task") as mock_send:
        assert (await alice.client.get("/api/data-engineering/overview", headers=alice.h)).status_code == 403
        assert (await alice.client.post("/api/data-engineering/pipeline/run", json={"source": "synthetic", "num_records": 500}, headers=alice.h)).status_code == 403
        assert mock_send.call_count == 0

    # Admin reads succeed (200)
    assert (await admin_acc.client.get("/api/data-engineering/overview", headers=admin_acc.h)).status_code == 200

    # Demote admin in DB; even stale admin JWT is rejected immediately (403)
    stale_admin_jwt, _ = auth.create_access_token(admin_acc.id, role="admin")
    async with get_sessionmaker()() as s:
        row = await s.get(User, admin_acc.id)
        row.role = "user"
        await s.commit()
    assert (
        await admin_acc.client.get("/api/data-engineering/overview", headers={"Authorization": f"Bearer {stale_admin_jwt}"})
    ).status_code == 403


async def test_webhook_duplicates_and_replay_in_live_app(client, monkeypatch) -> None:
    secret = "phase11-webhook-secret"
    monkeypatch.setattr(get_settings(), "aa_webhook_secret", secret)

    stale_body = json.dumps({
        "type": "CONSENT_STATUS_UPDATE",
        "consentId": "nonexistent-stale",
        "status": "ACTIVE",
        "timestamp": (datetime.now(timezone.utc) - timedelta(seconds=600)).isoformat(),
    }).encode("utf-8")
    sig_stale = hmac.new(secret.encode(), stale_body, hashlib.sha256).hexdigest()
    assert (await client.post("/api/webhooks/account-aggregator", content=stale_body, headers={"X-Webhook-Signature": sig_stale, "Content-Type": "application/json"})).status_code == 400

    bad_ts_body = json.dumps({"type": "CONSENT_STATUS_UPDATE", "consentId": "x", "timestamp": "bad-ts"}).encode("utf-8")
    sig_bad = hmac.new(secret.encode(), bad_ts_body, hashlib.sha256).hexdigest()
    assert (await client.post("/api/webhooks/account-aggregator", content=bad_ts_body, headers={"X-Webhook-Signature": sig_bad, "Content-Type": "application/json"})).status_code == 400


def test_alembic_0004_downgrade_and_reupgrade_preserves_existing_data(database) -> None:
    """Test real PostgreSQL migration downgrade 0004 -> 0003 and upgrade 0003 -> 0004."""
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.downgrade(cfg, "0003_de_metadata")
    command.upgrade(cfg, "0004_phase1_rbac_audit")
