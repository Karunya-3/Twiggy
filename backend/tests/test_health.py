"""Unit tests for configuration, MongoDB index specs, and /health endpoint."""

from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.database.collections import ALL_COLLECTIONS
from app.database.indexes import get_index_specs
from app.main import create_app


def test_cors_origins_restricted_to_frontend_url() -> None:
    settings = Settings(FRONTEND_URL="http://localhost:5173/")
    assert settings.cors_origins == ["http://localhost:5173"]
    assert "*" not in settings.cors_origins


def test_all_required_collections_and_indexes_defined() -> None:
    specs = get_index_specs()
    assert set(specs.keys()) == set(ALL_COLLECTIONS)

    users_idx = {idx.document["name"]: idx.document for idx in specs["users"]}
    assert users_idx["uniq_users_email"]["unique"] is True

    confirm_idx = {idx.document["name"]: idx.document for idx in specs["confirmations"]}
    assert confirm_idx["uniq_confirmations_id"]["unique"] is True
    assert confirm_idx["ttl_confirmations_expires_at"]["expireAfterSeconds"] == 0


def test_health_endpoint_ok() -> None:
    with (
        patch("app.main.connect_to_mongo", new=AsyncMock()),
        patch("app.main.ensure_collections", new=AsyncMock()),
        patch("app.main.ensure_indexes", new=AsyncMock()),
        patch("app.main.close_mongo_connection", new=AsyncMock()),
        patch("app.api.routes.health.ping_database", new=AsyncMock(return_value=True)),
    ):
        with TestClient(create_app()) as client:
            resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert "MONGODB_URI" not in resp.text


def test_health_endpoint_degraded_when_db_down() -> None:
    with (
        patch("app.main.connect_to_mongo", new=AsyncMock()),
        patch("app.main.ensure_collections", new=AsyncMock()),
        patch("app.main.ensure_indexes", new=AsyncMock()),
        patch("app.main.close_mongo_connection", new=AsyncMock()),
        patch("app.api.routes.health.ping_database", new=AsyncMock(return_value=False)),
    ):
        with TestClient(create_app()) as client:
            resp = client.get("/health")
    assert resp.status_code == 503
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["database"] == "disconnected"
