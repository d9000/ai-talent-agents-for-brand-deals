import os
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.commands import agreement_commands, approval_commands
from app.config import Settings
from app.db.session import session_factory
from app.entities.enums import ApprovalReasonCode
from app.main import create_app
from app.workflows import conversation_workflows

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


async def _creator_id(client: AsyncClient) -> str:
    response = await client.get("/api/v1/creators")
    assert response.status_code == 200
    return response.json()["items"][0]["id"]


async def _start_conversation(creator_id: str, body: str, brand: str) -> str:
    async with session_factory() as session:
        result = await conversation_workflows.start_conversation(
            session,
            Settings(_env_file=None, app_env="test"),
            creator_id=UUID(creator_id),
            brand_name=brand,
            body=body,
            client_message_id=f"product-{uuid4()}",
        )
    return str(result.conversation_id)


@pytest.mark.asyncio
async def test_creator_profile_settings_and_system_endpoints(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await _login(client)
        creator_id = await _creator_id(client)

        detail = await client.get(f"/api/v1/creators/{creator_id}")
        assert detail.status_code == 200
        assert detail.json()["display_name"]

        missing = await client.get(f"/api/v1/creators/{uuid4()}")
        assert missing.status_code == 404
        assert missing.json()["code"] == "NOT_FOUND"

        forbidden = await client.get(f"/api/v1/creators/{creator_id}/rate-card")
        assert forbidden.status_code == 403

        acting = await client.post(
            "/api/v1/auth/acting-as",
            json={"role": "creator", "creator_id": creator_id},
            headers={"X-CSRF-Token": csrf},
        )
        assert acting.status_code == 200
        creator_csrf = acting.json()["csrf_token"]

        rate_card = await client.get(f"/api/v1/creators/{creator_id}/rate-card")
        rules = await client.get(f"/api/v1/creators/{creator_id}/rules")
        voice = await client.get(f"/api/v1/creators/{creator_id}/voice")
        assert rate_card.status_code == 200
        assert rules.status_code == 200
        assert voice.status_code == 200

        updated_voice = await client.put(
            f"/api/v1/creators/{creator_id}/voice",
            json={
                "tone": voice.json()["tone"],
                "style": voice.json()["style"],
                "emoji_policy": voice.json()["emoji_policy"],
                "examples": voice.json()["examples"],
            },
            headers={"X-CSRF-Token": creator_csrf},
        )
        assert updated_voice.status_code == 200
        assert updated_voice.json()["tone"] == voice.json()["tone"]

        updated_rules = await client.put(
            f"/api/v1/creators/{creator_id}/rules",
            json={
                key: rules.json()[key]
                for key in (
                    "usage_rate_pct",
                    "usage_max_days",
                    "exclusivity_rate_pct",
                    "exclusivity_max_days",
                    "bundle_min_items",
                    "bundle_discount_pct",
                    "payment_terms_max_days",
                    "blocked_categories",
                    "approval_categories",
                    "approval_formats",
                    "notes",
                )
            },
            headers={"X-CSRF-Token": creator_csrf},
        )
        assert updated_rules.status_code == 200

        rate_payload = {
            "items": [
                {
                    "kind": item["kind"],
                    "list_price": item["list_price"],
                    "floor_price": item["floor_price"],
                    "unit": item["unit"],
                }
                for item in rate_card.json()["items"]
            ],
            "rules": updated_rules.json(),
        }
        updated_rate_card = await client.put(
            f"/api/v1/creators/{creator_id}/rate-card",
            json=rate_payload,
            headers={"X-CSRF-Token": creator_csrf},
        )
        assert updated_rate_card.status_code == 200
        assert updated_rate_card.json()["is_current"] is True

        duplicate = await client.put(
            f"/api/v1/creators/{creator_id}/rate-card",
            json={
                "items": [rate_payload["items"][0], rate_payload["items"][0]],
                "rules": updated_rules.json(),
            },
            headers={"X-CSRF-Token": creator_csrf},
        )
        assert duplicate.status_code == 422
        assert duplicate.json()["code"] == "BUSINESS_RULE_VIOLATION"

        system = await client.get("/api/v1/system/info")
        assert system.status_code == 200
        assert system.json()["version"] == "test-version"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as public:
        assert (await public.get("/healthz")).status_code == 200
        assert (await public.get("/readyz")).status_code == 200


@pytest.mark.asyncio
async def test_approval_and_agreement_endpoints(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await _login(client)
        creator_id = await _creator_id(client)
        conversation_id = await _start_conversation(
            creator_id,
            "We can offer $900 for a reel.",
            f"Approval Product {uuid4()}",
        )

        async with session_factory() as session:
            approval = await approval_commands.create_approval(
                session,
                conversation_id=UUID(conversation_id),
                reason_code=ApprovalReasonCode.BELOW_FLOOR,
                proposed_terms={"deliverables": []},
                terms_hash="terms-hash",
                agent_recommendation="Creator approval is required.",
            )
            approval_id = str(approval.id)
            await session.commit()

        acting = await client.post(
            "/api/v1/auth/acting-as",
            json={"role": "creator", "creator_id": creator_id},
            headers={"X-CSRF-Token": csrf},
        )
        creator_csrf = acting.json()["csrf_token"]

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
        summary = next(item for item in inbox_items if item["conversation_id"] == conversation_id)
        assert summary["last_message_preview"] == "We can offer $900 for a reel."
        assert summary["last_message_author"] == "brand"

        invalid_status = await client.get(f"/api/v1/creators/{creator_id}/approvals?status=nope")
        assert invalid_status.status_code == 400

        approvals = await client.get(
            f"/api/v1/creators/{creator_id}/approvals?status=pending&limit=100"
        )
        assert approvals.status_code == 200
        assert any(item["id"] == approval_id for item in approvals.json()["items"])

        detail = await client.get(f"/api/v1/approvals/{approval_id}")
        assert detail.status_code == 200
        assert detail.json()["reason_code"] == "BELOW_FLOOR"

        key = f"approval-{uuid4()}"
        decided = await client.post(
            f"/api/v1/approvals/{approval_id}/decision",
            json={"decision": "approve", "free_text": "Go ahead."},
            headers={"X-CSRF-Token": creator_csrf, "Idempotency-Key": key},
        )
        assert decided.status_code == 200
        assert decided.json()["approval"]["status"] == "approved"

        replay = await client.post(
            f"/api/v1/approvals/{approval_id}/decision",
            json={"decision": "approve", "free_text": "Go ahead."},
            headers={"X-CSRF-Token": creator_csrf, "Idempotency-Key": key},
        )
        assert replay.status_code == 200
        assert replay.json() == decided.json()

        conflict = await client.post(
            f"/api/v1/approvals/{approval_id}/decision",
            json={"decision": "reject", "free_text": "Changed my mind."},
            headers={"X-CSRF-Token": creator_csrf, "Idempotency-Key": key},
        )
        assert conflict.status_code == 409

        async with session_factory() as session:
            agreement = await agreement_commands.create_agreement(
                session,
                conversation_id=UUID(conversation_id),
                version=1,
                terms={},
                terms_hash="terms-hash",
                total=Decimal("1200.00"),
                currency="USD",
                first_offer_total=Decimal("900.00"),
                uplift_ratio=Decimal("1.3333"),
            )
            agreement_id = str(agreement.id)
            await session.commit()

        agreements = await client.get(f"/api/v1/creators/{creator_id}/agreements")
        assert agreements.status_code == 200
        assert any(item["id"] == agreement_id for item in agreements.json()["items"])

        agreement_detail = await client.get(f"/api/v1/agreements/{agreement_id}")
        assert agreement_detail.status_code == 200
        assert agreement_detail.json()["total"] == "1200.00"

        missing_agreement = await client.get(f"/api/v1/agreements/{uuid4()}")
        assert missing_agreement.status_code == 404
        missing_approval = await client.get(f"/api/v1/approvals/{uuid4()}")
        assert missing_approval.status_code == 404


@pytest.mark.asyncio
async def test_auth_error_branches(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        invalid = await client.post(
            "/api/v1/auth/login",
            json={"username": "demo", "password": "wrong"},
        )
        assert invalid.status_code == 401

        csrf = await _login(client)
        creator_id = await _creator_id(client)

        missing_creator = await client.post(
            "/api/v1/auth/acting-as",
            json={"role": "creator"},
            headers={"X-CSRF-Token": csrf},
        )
        assert missing_creator.status_code == 422

        invalid_brand = await client.post(
            "/api/v1/auth/acting-as",
            json={"role": "brand", "creator_id": creator_id},
            headers={"X-CSRF-Token": csrf},
        )
        assert invalid_brand.status_code == 422

        missing = await client.post(
            "/api/v1/auth/acting-as",
            json={"role": "creator", "creator_id": str(uuid4())},
            headers={"X-CSRF-Token": csrf},
        )
        assert missing.status_code == 404
