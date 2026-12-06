import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to run database-backed API tests.",
)


@pytest.fixture
def app():
    return create_app(Settings(app_env="test", app_version="test-version"))


async def _login(client: AsyncClient) -> str:
    response = await client.post(
        "/api/v1/auth/login",
        json={"username": "demo", "password": "change-me"},
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


@pytest.mark.asyncio
async def test_login_me_acting_as_and_logout(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await _login(client)

        me = await client.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["acting_role"] == "brand"

        creators = await client.get("/api/v1/creators")
        assert creators.status_code == 200
        creator_id = creators.json()["items"][0]["id"]

        acting = await client.post(
            "/api/v1/auth/acting-as",
            json={"role": "creator", "creator_id": creator_id},
            headers={"X-CSRF-Token": csrf},
        )
        assert acting.status_code == 200
        assert acting.json()["acting_creator_id"] == creator_id

        missing_csrf = await client.post(
            "/api/v1/auth/acting-as",
            json={"role": "brand"},
        )
        assert missing_csrf.status_code == 403
        assert missing_csrf.json()["code"] == "CSRF_FAILED"

        logout = await client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": csrf},
        )
        assert logout.status_code == 200

        after = await client.get("/api/v1/auth/me")
        assert after.status_code == 401


@pytest.mark.asyncio
async def test_auth_is_required(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/creators")

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHENTICATED"


@pytest.mark.asyncio
async def test_validation_errors_use_problem_json(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/v1/auth/login", json={"username": "demo"})

    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_conversation_flow(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await _login(client)
        creators = await client.get("/api/v1/creators")
        creator_id = creators.json()["items"][0]["id"]

        inbox_before = await client.get(
            f"/api/v1/creators/{creator_id}/conversations?filter=all&limit=20"
        )
        seeded_conversation_id = next(
            item["conversation_id"]
            for item in inbox_before.json()["items"]
            if item["status"] == "closed"
        )
        seeded_sheet = await client.get(
            f"/api/v1/conversations/{seeded_conversation_id}/deal-sheet"
        )
        assert seeded_sheet.json()["lines"][0]["floor_price"] is None

        created = await client.post(
            "/api/v1/conversations",
            json={
                "creator_id": creator_id,
                "brand_name": f"API Test {uuid4()}",
                "message": "We have $800 for a Reel.",
                "client_message_id": "api-test-1",
            },
            headers={"X-CSRF-Token": csrf},
        )
        assert created.status_code == 201
        conversation_id = created.json()["conversation_id"]

        sent = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"body": "Can you do $1,200 all-in?", "client_message_id": "api-test-2"},
            headers={"X-CSRF-Token": csrf},
        )
        assert sent.status_code == 202

        messages = await client.get(f"/api/v1/conversations/{conversation_id}/messages")
        assert messages.status_code == 200
        assert len(messages.json()["items"]) == 2

        deal_sheet = await client.get(f"/api/v1/conversations/{conversation_id}/deal-sheet")
        assert deal_sheet.status_code == 200
        assert deal_sheet.json()["lines"] == []

        switched = await client.post(
            "/api/v1/auth/acting-as",
            json={"role": "creator", "creator_id": creator_id},
            headers={"X-CSRF-Token": csrf},
        )
        assert switched.status_code == 200

        creator_deal_sheet = await client.get(
            f"/api/v1/conversations/{seeded_conversation_id}/deal-sheet"
        )
        assert creator_deal_sheet.json()["lines"][0]["floor_price"] == "950.00"

        rate_card = await client.get(f"/api/v1/creators/{creator_id}/rate-card")
        assert rate_card.status_code == 200
        assert rate_card.json()["items"][0]["floor_price"] == "950.00"

        inbox_items = []
        cursor = None
        while True:
            params = {"filter": "all", "limit": 100}
            if cursor is not None:
                params["cursor"] = cursor
            inbox = await client.get(
                f"/api/v1/creators/{creator_id}/conversations",
                params=params,
            )
            assert inbox.status_code == 200
            inbox_items.extend(inbox.json()["items"])
            cursor = inbox.json()["next_cursor"]
            if cursor is None:
                break
        assert any(item["conversation_id"] == conversation_id for item in inbox_items)


@pytest.mark.asyncio
async def test_idempotency_key_replays_and_conflicts(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await _login(client)
        creators = await client.get("/api/v1/creators")
        creator_id = creators.json()["items"][0]["id"]
        key = f"idem-{uuid4()}"
        payload = {
            "creator_id": creator_id,
            "brand_name": f"Idempotent {uuid4()}",
            "message": "We have $800 for a Reel.",
            "client_message_id": f"idem-message-{uuid4()}",
        }

        first = await client.post(
            "/api/v1/conversations",
            json=payload,
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": key},
        )
        assert first.status_code == 201
        replay = await client.post(
            "/api/v1/conversations",
            json=payload,
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": key},
        )
        assert replay.status_code == 201
        assert replay.json() == first.json()

        conflict = await client.post(
            "/api/v1/conversations",
            json={**payload, "brand_name": "Different Brand"},
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": key},
        )
        assert conflict.status_code == 409
        assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"
