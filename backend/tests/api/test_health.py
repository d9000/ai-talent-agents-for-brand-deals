import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def app(tmp_path):
    return create_app(
        Settings(
            app_version="test-version",
            app_env="development",
            frontend_dist_dir=tmp_path / "missing-dist",
        )
    )


@pytest.mark.asyncio
async def test_healthz_returns_ok(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "test-version"}
    assert response.headers["X-Request-ID"]


@pytest.mark.asyncio
async def test_system_info_returns_app_metadata(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/system/info")

    assert response.status_code == 200
    assert response.json() == {
        "name": "AI Talent Agent",
        "version": "test-version",
        "environment": "development",
    }


@pytest.mark.asyncio
async def test_root_returns_status_when_frontend_is_not_built(app) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_spa_fallback_serves_index(tmp_path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>spa</html>", encoding="utf-8")

    app = create_app(
        Settings(
            app_version="test-version",
            app_env="development",
            frontend_dist_dir=dist,
        )
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/creators/lucia/inbox")

    assert response.status_code == 200
    assert "spa" in response.text
