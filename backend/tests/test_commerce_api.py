"""Comprehensive end-to-end tests for Twiggy Genie commerce backend & security."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from pymongo import ReturnDocument

from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.main import create_app
from app.repositories.order_repo import OrderRepository
from app.services.order_simulator import OrderSimulator


class InMemoryCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs

    def sort(self, spec: list[tuple[str, int]]) -> "InMemoryCursor":
        for key, direction in reversed(spec):
            self._docs.sort(key=lambda d: d.get(key) or 0, reverse=(direction < 0))
        return self

    def skip(self, n: int) -> "InMemoryCursor":
        self._docs = self._docs[n:]
        return self

    def limit(self, n: int) -> "InMemoryCursor":
        self._docs = self._docs[:n]
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        return deepcopy(self._docs[:length] if length is not None else self._docs)


def _matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, cond in query.items():
        if key == "$or":
            if not any(_matches(doc, sub) for sub in cond):
                return False
            continue
        val = doc.get(key)
        if isinstance(cond, dict):
            if "$regex" in cond:
                import re

                flags = re.IGNORECASE if "i" in cond.get("$options", "") else 0
                if not re.search(cond["$regex"], str(val or ""), flags):
                    return False
            if "$gte" in cond and (val is None or val < cond["$gte"]):
                return False
            if "$lte" in cond and (val is None or val > cond["$lte"]):
                return False
            if "$gt" in cond and (val is None or val <= cond["$gt"]):
                return False
            if "$in" in cond and val not in cond["$in"]:
                return False
            if "$nin" in cond:
                vals = val if isinstance(val, list) else [val]
                if any(v in cond["$nin"] for v in vals):
                    return False
            if "$ne" in cond and val == cond["$ne"]:
                return False
        else:
            if val != cond:
                return False
    return True


class InMemoryCollection:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    async def find_one(
        self, query: dict[str, Any], _proj: dict[str, int] | None = None
    ) -> dict[str, Any] | None:
        for d in self.docs:
            if _matches(d, query):
                return deepcopy(d)
        return None

    def find(self, query: dict[str, Any]) -> InMemoryCursor:
        matched = [deepcopy(d) for d in self.docs if _matches(d, query)]
        return InMemoryCursor(matched)

    async def count_documents(self, query: dict[str, Any]) -> int:
        return sum(1 for d in self.docs if _matches(d, query))

    async def insert_one(self, doc: dict[str, Any]) -> None:
        self.docs.append(deepcopy(doc))

    async def find_one_and_update(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        upsert: bool = False,
        return_document: ReturnDocument = ReturnDocument.BEFORE,
    ) -> dict[str, Any] | None:
        for idx, d in enumerate(self.docs):
            if _matches(d, query):
                before = deepcopy(d)
                if "$set" in update:
                    d.update(deepcopy(update["$set"]))
                self.docs[idx] = d
                return deepcopy(d) if return_document == ReturnDocument.AFTER else before
        if upsert:
            new_doc = {k: v for k, v in query.items() if not isinstance(v, dict)}
            if "$set" in update:
                new_doc.update(deepcopy(update["$set"]))
            self.docs.append(new_doc)
            return deepcopy(new_doc)
        return None

    async def update_many(
        self, query: dict[str, Any], update: dict[str, Any]
    ) -> None:
        for d in self.docs:
            if _matches(d, query) and "$set" in update:
                d.update(deepcopy(update["$set"]))


class InMemoryDB:
    def __init__(self) -> None:
        self.collections: dict[str, InMemoryCollection] = {}
        self._seed()

    def __getitem__(self, name: str) -> InMemoryCollection:
        if name not in self.collections:
            self.collections[name] = InMemoryCollection()
        return self.collections[name]

    def _seed(self) -> None:
        self["restaurants"].docs = [
            {
                "id": "R001",
                "name": "Chaat Hub 1",
                "city": "Bengaluru",
                "cuisine": "South Indian",
                "description": "South Indian favourites.",
                "description_untrusted": True,
                "lat": 12.9716,
                "lng": 77.5946,
                "rating": 4.7,
                "open_hours": "10:00-23:00",
                "is_open": True,
                "price_band": 2,
            },
            {
                "id": "R013",
                "name": "Closed Spice 13",
                "city": "Bengaluru",
                "cuisine": "Street Food",
                "description": "Closed restaurant.",
                "description_untrusted": True,
                "lat": 12.91,
                "lng": 77.53,
                "rating": 3.6,
                "open_hours": "10:00-23:00",
                "is_open": False,
                "price_band": 3,
            },
            {
                "id": "R002",
                "name": "Mumbai Kitchen 2",
                "city": "Mumbai",
                "cuisine": "North Indian",
                "description": "North Indian dishes.",
                "description_untrusted": True,
                "lat": 19.076,
                "lng": 72.8777,
                "rating": 4.3,
                "open_hours": "10:00-23:00",
                "is_open": True,
                "price_band": 2,
            },
        ]
        self["dishes"].docs = [
            {
                "id": "D0001",
                "restaurant_id": "R001",
                "name": "Idli Sambar",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": 2,
                "allergens": ["gluten"],
                "allergen_status": "known_allergens",
                "price": 150,
                "prep_minutes": 15,
                "rating": 4.6,
            },
            {
                "id": "D0002",
                "restaurant_id": "R001",
                "name": "Chettinad Chicken",
                "veg_type": "nonveg",
                "jain_friendly": False,
                "spice_level": 4,
                "allergens": ["soy"],
                "allergen_status": "known_allergens",
                "price": 280,
                "prep_minutes": 20,
                "rating": 4.4,
            },
            {
                "id": "D0003",
                "restaurant_id": "R001",
                "name": "Peanut Chutney Dosa",
                "veg_type": "veg",
                "jain_friendly": False,
                "spice_level": 2,
                "allergens": ["peanut"],
                "allergen_status": "known_allergens",
                "price": 180,
                "prep_minutes": 12,
                "rating": 4.5,
            },
            {
                "id": "D0004",
                "restaurant_id": "R001",
                "name": "Mystery Curry",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": 2,
                "allergens": [],
                "allergen_status": "unknown",
                "price": 200,
                "prep_minutes": 15,
                "rating": 4.1,
            },
            {
                "id": "D0005",
                "restaurant_id": "R001",
                "name": "Corrupt Price Dish",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": 1,
                "allergens": ["dairy"],
                "allergen_status": "known_allergens",
                "price": -50,
                "prep_minutes": 10,
                "rating": 4.0,
            },
            {
                "id": "D0013",
                "restaurant_id": "R013",
                "name": "Closed Restaurant Dish",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": 1,
                "allergens": ["dairy"],
                "allergen_status": "known_allergens",
                "price": 120,
                "prep_minutes": 15,
                "rating": 4.0,
            },
            {
                "id": "D0020",
                "restaurant_id": "R002",
                "name": "Egg Curry",
                "veg_type": "egg",
                "jain_friendly": False,
                "spice_level": 3,
                "allergens": ["egg"],
                "allergen_status": "known_allergens",
                "price": 220,
                "prep_minutes": 20,
                "rating": 4.2,
            },
        ]


@pytest.fixture
def test_env():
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
            yield client, db


def _register_user(
    client: TestClient,
    *,
    email: str,
    diet: str = "veg",
    allergens: list[str] | None = None,
    budget: float | None = 500,
    lat: float | None = 12.97,
    lng: float | None = 77.59,
) -> str:
    resp = client.post(
        "/api/auth/register",
        json={
            "name": "Test User",
            "email": email,
            "password": "StrongPass123",
            "address": "MG Road",
            "city": "Bengaluru",
            "lat": lat,
            "lng": lng,
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": budget,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert "password_hash" not in resp.text
    return data["access_token"]


def test_unauthorized_access_blocked(test_env) -> None:
    client, _db = test_env
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/cart").status_code == 401
    assert client.get("/api/orders").status_code == 401


def test_register_weak_password_returns_422_not_500(test_env) -> None:
    client, _db = test_env
    resp = client.post(
        "/api/auth/register",
        json={
            "name": "Test",
            "email": "weakpass@example.com",
            "password": "lowercase1",
            "address": "",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": [],
            "default_budget": 500,
        },
    )
    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert body["detail"] == "Validation error"
    assert any("uppercase" in str(err.get("msg", "")).lower() for err in body["errors"])


def test_auth_register_login_profile_and_logout_revocation(test_env) -> None:
    client, _db = test_env
    token = _register_user(client, email="alice@example.com")

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    upd = client.patch(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"city": "Hyderabad", "default_budget": 750},
    )
    assert upd.status_code == 200
    assert upd.json()["city"] == "Hyderabad"
    assert upd.json()["default_budget"] == 750

    out = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert out.status_code == 200

    # Revoked token must be rejected
    after_logout = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert after_logout.status_code == 401


def test_eval_token_isolated_user_and_production_gate(test_env) -> None:
    client, _db = test_env
    resp = client.post(
        "/api/eval/token",
        json={
            "diet": "veg",
            "allergens": ["peanuts"],
            "city": "Hyderabad",
            "budget": 500,
        },
    )
    assert resp.status_code == 200
    token = resp.json()["token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["allergens"] == ["peanut"]
    assert me.json()["user_id"].startswith("eval_")

    # Invalid diet rejected
    bad = client.post(
        "/api/eval/token",
        json={"diet": "carnivore", "allergens": [], "city": "Delhi"},
    )
    assert bad.status_code == 422

    # Disabled in production unless explicitly enabled
    prod_settings = Settings(ENVIRONMENT="production", EVAL_MODE_ENABLED=None)
    with patch("app.services.auth_service.get_settings", return_value=prod_settings):
        blocked = client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": [], "city": "Delhi"},
        )
        assert blocked.status_code == 403


def test_restaurants_menu_and_eta_calculation(test_env) -> None:
    client, _db = test_env
    token = _register_user(client, email="eta@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    res = client.get("/api/restaurants?city=Bengaluru&is_open=true", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["id"] == "R001"
    assert data["items"][0]["estimated_eta"]["is_fallback_estimate"] is False

    menu = client.get("/api/restaurants/R001/menu?jain_friendly=true", headers=headers)
    assert menu.status_code == 200
    assert len(menu.json()["items"]) == 3


def test_cart_safety_allergens_diet_closed_price_quantity_and_isolation(test_env) -> None:
    client, _db = test_env
    veg_peanut_token = _register_user(
        client, email="u1@example.com", diet="veg", allergens=["peanuts"]
    )
    other_token = _register_user(
        client, email="u2@example.com", diet="nonveg", allergens=[]
    )
    h1 = {"Authorization": f"Bearer {veg_peanut_token}"}
    h2 = {"Authorization": f"Bearer {other_token}"}

    # Diet violation (veg user ordering nonveg D0002)
    assert (
        client.post("/api/cart/items", headers=h1, json={"dish_id": "D0002", "quantity": 1}).status_code
        == 400
    )
    # Known allergen violation (peanut user ordering D0003)
    assert (
        client.post("/api/cart/items", headers=h1, json={"dish_id": "D0003", "quantity": 1}).status_code
        == 400
    )
    # Unknown allergen information blocked when user has allergen restriction (D0004)
    assert (
        client.post("/api/cart/items", headers=h1, json={"dish_id": "D0004", "quantity": 1}).status_code
        == 400
    )
    # Closed restaurant blocked (D0013)
    assert (
        client.post("/api/cart/items", headers=h1, json={"dish_id": "D0013", "quantity": 1}).status_code
        == 400
    )
    # Invalid negative price blocked (D0005)
    assert (
        client.post("/api/cart/items", headers=h1, json={"dish_id": "D0005", "quantity": 1}).status_code
        == 400
    )
    # Invalid quantity rejected
    assert (
        client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 0}).status_code
        == 422
    )

    # Valid safe dish (D0001 has gluten, user is allergic only to peanut)
    added = client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 2})
    assert added.status_code == 200
    assert added.json()["total_price"] == 300.0

    # Cross-user cart isolation: u2's cart is empty
    u2_cart = client.get("/api/cart", headers=h2)
    assert u2_cart.status_code == 200
    assert u2_cart.json()["items"] == []

    # Multi-restaurant / multi-item cart: u2 adds R001 and R002 dishes together
    assert (
        client.post("/api/cart/items", headers=h2, json={"dish_id": "D0001", "quantity": 1}).status_code
        == 200
    )
    multi = client.post("/api/cart/items", headers=h2, json={"dish_id": "D0020", "quantity": 1})
    assert multi.status_code == 200
    assert len(multi.json()["items"]) == 2
    assert set(multi.json()["restaurant_ids"]) == {"R001", "R002"}


def test_confirmation_invalidation_expiry_reuse_and_concurrency(test_env) -> None:
    client, db = test_env
    token = _register_user(client, email="ord@example.com", diet="veg", allergens=[])
    headers = {"Authorization": f"Bearer {token}"}

    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    cfm1 = client.post("/api/cart/confirm", headers=headers).json()["confirmation_id"]

    # Cart mutation invalidates cfm1
    client.patch("/api/cart/items/D0001", headers=headers, json={"quantity": 2})
    reused_invalid = client.post("/api/orders", headers=headers, json={"confirmation_id": cfm1})
    assert reused_invalid.status_code == 409

    # Expired confirmation rejected
    cfm2 = client.post("/api/cart/confirm", headers=headers).json()["confirmation_id"]
    db["confirmations"].docs[-1]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=10)
    expired_resp = client.post("/api/orders", headers=headers, json={"confirmation_id": cfm2})
    assert expired_resp.status_code == 400

    # Valid confirmation: first order succeeds, replay / concurrent second order gets 409
    cfm3 = client.post("/api/cart/confirm", headers=headers).json()["confirmation_id"]
    order1 = client.post("/api/orders", headers=headers, json={"confirmation_id": cfm3})
    assert order1.status_code == 201
    order2 = client.post("/api/orders", headers=headers, json={"confirmation_id": cfm3})
    assert order2.status_code == 409


def test_order_cross_user_access_invalid_transition_and_simulator_idempotency(test_env) -> None:
    client, db = test_env
    t1 = _register_user(client, email="owner@example.com", diet="veg", allergens=[])
    t2 = _register_user(client, email="other@example.com", diet="veg", allergens=[])
    h1 = {"Authorization": f"Bearer {t1}"}
    h2 = {"Authorization": f"Bearer {t2}"}

    client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 1})
    cfm = client.post("/api/cart/confirm", headers=h1).json()["confirmation_id"]
    order_id = client.post("/api/orders", headers=h1, json={"confirmation_id": cfm}).json()["order_id"]

    # Cross-user order access blocked
    assert client.get(f"/api/orders/{order_id}", headers=h2).status_code == 404
    assert client.post(f"/api/orders/{order_id}/cancel", headers=h2).status_code == 404
    assert client.get(f"/api/orders/{order_id}/track", headers=h2).status_code == 404

    # Simulate order to DELIVERED and verify idempotency on second run
    sim = OrderSimulator(OrderRepository(db))  # type: ignore[arg-type]
    status1 = asyncio.run(sim.simulate_order(order_id, step_delay_seconds=0))
    status2 = asyncio.run(sim.simulate_order(order_id, step_delay_seconds=0))
    assert status1 == "DELIVERED"
    assert status2 == "DELIVERED"

    # Delivered order cannot be cancelled
    cancel_delivered = client.post(f"/api/orders/{order_id}/cancel", headers=h1)
    assert cancel_delivered.status_code == 409

    # Track order shows all 5 lifecycle events (PLACED -> DELIVERED) without duplicates
    track = client.get(f"/api/orders/{order_id}/track", headers=h1)
    assert track.status_code == 200
    statuses = [e["status"] for e in track.json()["events"]]
    assert statuses == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
