"""Tests for persistent user preference memory (Stage 9, Phase 2)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_db
from app.database.collections import USER_PREFERENCES_COLLECTION
from app.database.indexes import get_index_specs
from app.main import create_app
from app.repositories.order_repo import OrderRepository
from app.repositories.preference_repo import PreferenceRepository
from app.repositories.restaurant_repo import RestaurantRepository
from app.services.order_simulator import OrderSimulator
from app.services.preference_service import PreferenceService
from tests.test_commerce_api import InMemoryDB, _register_user


def test_user_preferences_index_is_unique_per_user() -> None:
    specs = get_index_specs()
    assert USER_PREFERENCES_COLLECTION in specs
    pref_idx = {
        idx.document["name"]: idx.document
        for idx in specs[USER_PREFERENCES_COLLECTION]
    }
    assert pref_idx["uniq_user_preferences_user_id"]["unique"] is True


@pytest.mark.asyncio
async def test_preferences_updated_only_on_delivered_orders_and_idempotent() -> None:
    db = InMemoryDB()
    pref_service = PreferenceService(
        PreferenceRepository(db),  # type: ignore[arg-type]
        RestaurantRepository(db),  # type: ignore[arg-type]
    )

    # Non-delivered orders must NOT update preferences
    placed_order = {
        "order_id": "ord_1",
        "user_id": "usr_pref",
        "restaurant_id": "R001",
        "items": [
            {"dish_id": "D0001", "restaurant_id": "R001", "dish_name": "Idli Sambar", "quantity": 2}
        ],
        "total_price": 300.0,
        "status": "PLACED",
        "created_at": datetime(2026, 12, 26, 13, 0, tzinfo=timezone.utc),
    }
    assert await pref_service.record_delivered_order(placed_order) is None
    assert (await pref_service.get_preferences("usr_pref"))["total_completed_orders"] == 0

    cancelled_order = {**placed_order, "status": "CANCELLED"}
    assert await pref_service.record_delivered_order(cancelled_order) is None
    assert (await pref_service.get_preferences("usr_pref"))["total_completed_orders"] == 0

    # DELIVERED order with 2 items updates all preference fields
    delivered_order = {
        **placed_order,
        "status": "DELIVERED",
        "items": [
            {"dish_id": "D0001", "restaurant_id": "R001", "dish_name": "Idli Sambar", "quantity": 2},
            {"dish_id": "D0004", "restaurant_id": "R001", "dish_name": "Mystery Curry", "quantity": 1},
        ],
        "total_price": 500.0,
    }
    await pref_service.record_delivered_order(delivered_order)
    # Duplicate call on same order_id must be idempotent
    await pref_service.record_delivered_order(delivered_order)

    prefs = await pref_service.get_preferences("usr_pref")
    assert prefs["total_completed_orders"] == 1
    assert prefs["typical_order_budget"] == 500.0
    assert prefs["frequently_ordered_dishes"][0]["dish_id"] == "D0001"
    assert prefs["frequently_ordered_dishes"][0]["count"] == 2
    assert prefs["favourite_restaurants"][0]["restaurant_id"] == "R001"
    assert prefs["cuisine_preferences"]["South Indian"] == 1
    assert prefs["preferred_order_times"]["lunch"] == 1
    assert len(prefs["frequently_ordered_combinations"]) == 1


def test_simulator_triggers_preference_extraction_and_endpoint_returns_it() -> None:
    db = InMemoryDB()
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db

    with (
        patch("app.main.connect_to_mongo", new=AsyncMock(return_value=db)),
        patch("app.main.ensure_collections", new=AsyncMock()),
        patch("app.main.ensure_indexes", new=AsyncMock()),
        patch("app.main.close_mongo_connection", new=AsyncMock()),
        patch("app.api.routes.orders.schedule_order_simulation"),
    ):
        with TestClient(app) as client:
            token = _register_user(client, email="prefuser@example.com", diet="veg", allergens=[])
            headers = {"Authorization": f"Bearer {token}"}

            client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
            cfm = client.post("/api/cart/confirm", headers=headers).json()["confirmation_id"]
            order_id = client.post("/api/orders", headers=headers, json={"confirmation_id": cfm}).json()["order_id"]

            # Before delivery, preferences are empty
            before = client.get("/api/auth/me/preferences", headers=headers).json()
            assert before["total_completed_orders"] == 0

            # Simulate delivery
            sim = OrderSimulator(
                OrderRepository(db),  # type: ignore[arg-type]
                preference_service=PreferenceService(
                    PreferenceRepository(db),  # type: ignore[arg-type]
                    RestaurantRepository(db),  # type: ignore[arg-type]
                ),
            )
            asyncio.run(sim.simulate_order(order_id, step_delay_seconds=0))

            after = client.get("/api/auth/me/preferences", headers=headers).json()
            assert after["total_completed_orders"] == 1
            assert after["frequently_ordered_dishes"][0]["dish_id"] == "D0001"
