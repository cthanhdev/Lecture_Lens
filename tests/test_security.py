"""
Security and Health Check Tests for LectureLens Core Backend.
Verifies optional X-API-Key enforcement (open when API_KEY is empty, 401 when configured
and missing/invalid) and public `/api/v1/health` access.
"""
import pytest
from httpx import ASGITransport, AsyncClient

from lecturelens.config import Settings
from lecturelens.main import app


@pytest.mark.asyncio
async def test_health_endpoint_is_always_public(monkeypatch):
    monkeypatch.setattr(
        "lecturelens.api.security.get_settings",
        lambda: Settings(API_KEY="secret-token-123"),
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "HEALTHY"
        assert data["service"] == "lecturelens-core"
        assert "configured_device" in data
        assert "resolved_device" in data
        assert "models" in data


@pytest.mark.asyncio
async def test_protected_endpoint_open_when_api_key_empty(monkeypatch):
    monkeypatch.setattr(
        "lecturelens.api.security.get_settings",
        lambda: Settings(API_KEY=""),
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/rag/presets")
        assert response.status_code == 200


@pytest.mark.asyncio
async def test_protected_endpoint_missing_api_key_returns_401(monkeypatch):
    monkeypatch.setattr(
        "lecturelens.api.security.get_settings",
        lambda: Settings(API_KEY="secret-token-123"),
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/rag/presets")
        assert response.status_code == 401
        assert "Invalid or missing X-API-Key" in response.json()["detail"]


@pytest.mark.asyncio
async def test_protected_endpoint_invalid_api_key_returns_401(monkeypatch):
    monkeypatch.setattr(
        "lecturelens.api.security.get_settings",
        lambda: Settings(API_KEY="secret-token-123"),
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/v1/rag/presets",
            headers={"X-API-Key": "completely_wrong_secret"},
        )
        assert response.status_code == 401
        assert "Invalid or missing X-API-Key" in response.json()["detail"]


@pytest.mark.asyncio
async def test_protected_endpoint_valid_api_key_returns_200(monkeypatch):
    monkeypatch.setattr(
        "lecturelens.api.security.get_settings",
        lambda: Settings(API_KEY="secret-token-123"),
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/v1/rag/presets",
            headers={"X-API-Key": "secret-token-123"},
        )
        assert response.status_code == 200
