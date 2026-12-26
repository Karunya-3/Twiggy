"""Tests for Hinglish NLU, shared-link group orders, and time/weather suggestions."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from agent.intent_parser import parse_user_intent
from app.api.deps import get_db
from app.main import create_app
from tests.test_commerce_api import InMemoryDB, _register_user


def test_hinglish_intent_parsing() -> None:
    profile = {"diet": "veg", "allergens": [], "city": "Bengaluru", "default_budget": 500}
    parsed = parse_user_intent(
        "300 ke andar kuch teekha shakahari mangwao, 30 minute mein",
        user_profile=profile,
    )
    assert parsed.explicit_diet == "veg"
    assert parsed.spice_preference == 4
    assert parsed.budget == 300.0
    assert parsed.max_eta_minutes == 30

    confirm = parse_user_intent(
        "haan order kar do",
        user_profile=profile,
        context={"active_confirmation_id": "cfm_123"},
    )
    assert confirm.is_explicit_approval is True
    assert confirm.intent == "confirm_order"


def test_group_order_create_friend_add_and_host_checkout() -> None:
    db = InMemoryDB()
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db

    with (
        patch("app.main.connect_to_mongo", new=AsyncMock(return_value=db)),
        patch("app.main.ensure_collections", new=AsyncMock()),
        patch("app.main.ensure_indexes", new=AsyncMock()),
        patch("app.main.close_mongo_connection", new=AsyncMock()),
    ):
        with TestClient(app) as client:
            host_tok = _register_user(client, email="host@example.com", diet="veg")
            other_tok = _register_user(client, email="friend@example.com", diet="veg")
            host_hdr = {"Authorization": f"Bearer {host_tok}"}
            other_hdr = {"Authorization": f"Bearer {other_tok}"}

            # Host creates group order
            grp = client.post("/api/group-orders", headers=host_hdr, json={"title": "Office Lunch"})
            assert grp.status_code == 201
            share_token = grp.json()["share_token"]

            # Friend adds a safe dish via shared token
            added = client.post(
                f"/api/group-orders/{share_token}/items",
                json={"participant_name": "Rohan", "dish_id": "D0001", "quantity": 2},
            )
            assert added.status_code == 200
            assert added.json()["total_price"] == 300.0
            assert added.json()["items"][0]["participant_name"] == "Rohan"

            # Non-host cannot checkout
            forbidden = client.post(f"/api/group-orders/{share_token}/checkout", headers=other_hdr)
            assert forbidden.status_code == 403

            # Host checks out into their cart
            checked = client.post(f"/api/group-orders/{share_token}/checkout", headers=host_hdr)
            assert checked.status_code == 200
            assert checked.json()["total_price"] == 300.0
            assert len(checked.json()["items"]) == 1


def test_contextual_suggestions_respect_safety_and_weather_fallback() -> None:
    db = InMemoryDB()
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db

    with (
        patch("app.main.connect_to_mongo", new=AsyncMock(return_value=db)),
        patch("app.main.ensure_collections", new=AsyncMock()),
        patch("app.main.ensure_indexes", new=AsyncMock()),
        patch("app.main.close_mongo_connection", new=AsyncMock()),
        patch(
            "app.services.suggestion_service.fetch_weather_context",
            new=AsyncMock(return_value={"available": True, "condition": "rainy", "temperature_c": 22.5}),
        ),
    ):
        with TestClient(app) as client:
            tok = _register_user(client, email="sug@example.com", diet="veg", allergens=["peanut"])
            resp = client.get("/api/suggestions", headers={"Authorization": f"Bearer {tok}"})
            assert resp.status_code == 200
            data = resp.json()
            assert data["weather"]["condition"] == "rainy"
            assert "Rainy weather" in data["headline"]
            # Only safe veg, non-peanut dishes returned (D0001)
            dish_ids = [s["dish_id"] for s in data["suggestions"]]
            assert "D0001" in dish_ids
            assert "D0002" not in dish_ids
            assert "D0003" not in dish_ids
