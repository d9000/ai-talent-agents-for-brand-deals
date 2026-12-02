import os
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import Settings
from app.db.models import AuthSession
from app.db.session import session_factory
from app.main import create_app

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to run database-backed API tests.",
)


@pytest.fixture
def app():
    return create_app(Settings(app_env="test", app_version="test-version"))


async def _login(client: AsyncClient, **headers: str) -> str:
    response = await client.post(
        "/api/v1/auth/login",
        json={"username": "demo", "password": "change-me"},
        headers=headers,
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


def test_security_headers_are_present() -> None:
    from fastapi.testclient import TestClient

    app = create_app(Settings(app_env="test", app_version="test-version"))
    response = TestClient(app).get("/healthz")

    assert response.status_code == 200
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "same-origin"
    assert response.headers["x-frame-options"] == "DENY"
    assert "strict-transport-security" not in response.headers


def test_production_security_headers_add_hsts() -> None:
    from fastapi.testclient import TestClient

    app = create_app(Settings(app_env="production", app_version="test-version"))
    response = TestClient(app).get("/healthz")

    assert response.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"


@pytest.mark.asyncio
async def test_login_rejects_foreign_origin_and_cross_site_metadata(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        foreign_origin = await client.post(
            "/api/v1/auth/login",
            json={"username": "demo", "password": "change-me"},
            headers={"Origin": "https://evil.test"},
        )
        assert foreign_origin.status_code == 403
        assert foreign_origin.json()["code"] == "CSRF_FAILED"

        cross_site = await client.post(
            "/api/v1/auth/login",
            json={"username": "demo", "password": "change-me"},
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        assert cross_site.status_code == 403

        await _login(client)


@pytest.mark.asyncio
async def test_login_rate_limit_returns_retry_after(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for _ in range(5):
            response = await client.post(
                "/api/v1/auth/login",
                json={"username": "demo", "password": "wrong"},
            )
            assert response.status_code == 401

        limited = await client.post(
            "/api/v1/auth/login",
            json={"username": "demo", "password": "wrong"},
        )
        assert limited.status_code == 429
        assert limited.json()["code"] == "RATE_LIMITED"
        assert limited.headers["retry-after"] == "60"


@pytest.mark.asyncio
async def test_mutation_rejects_cross_site_fetch_metadata(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await _login(client)
        response = await client.post(
            "/api/v1/auth/acting-as",
            json={"role": "brand"},
            headers={"X-CSRF-Token": csrf, "Sec-Fetch-Site": "cross-site"},
        )
        assert response.status_code == 403
        assert response.json()["code"] == "CSRF_FAILED"


@pytest.mark.asyncio
async def test_creator_cannot_access_another_creators_conversation(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await _login(client)
        creators = (await client.get("/api/v1/creators")).json()["items"]
        assert len(creators) >= 2
        other_creator = creators[1]
        inbox = await client.get(
            f"/api/v1/creators/{other_creator['id']}/conversations?filter=all&limit=100"
        )
        assert inbox.status_code == 200
        conversation_id = inbox.json()["items"][0]["conversation_id"]

        brand_view = await client.get(f"/api/v1/conversations/{conversation_id}")
        assert brand_view.status_code == 200

        acting = await client.post(
            "/api/v1/auth/acting-as",
            json={"role": "creator", "creator_id": creators[0]["id"]},
            headers={"X-CSRF-Token": csrf},
        )
        assert acting.status_code == 200

        assert (await client.get(f"/api/v1/conversations/{conversation_id}")).status_code == 404
        assert (
            await client.get(f"/api/v1/conversations/{conversation_id}/messages")
        ).status_code == 404
        assert (
            await client.get(f"/api/v1/conversations/{conversation_id}/deal-sheet")
        ).status_code == 404
        assert (
            await client.get(f"/api/v1/conversations/{conversation_id}/events")
        ).status_code == 404


@pytest.mark.asyncio
async def test_login_records_metadata_and_activity_touches_idle_session(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await _login(client, **{"User-Agent": "security-test-agent"})

        async with session_factory() as session:
            row = await session.scalar(select(AuthSession).order_by(AuthSession.created_at.desc()))
            assert row is not None
            session_id = row.id
            assert row.user_agent == "security-test-agent"
            row.last_seen_at = datetime.now(tz=UTC) - timedelta(minutes=2)
            await session.commit()

        me = await client.get("/api/v1/auth/me")
        assert me.status_code == 200

        async with session_factory() as session:
            row = await session.get(AuthSession, session_id)
            assert row is not None
            assert row.last_seen_at > datetime.now(tz=UTC) - timedelta(minutes=1)
