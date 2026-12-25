"""Repository for restaurants and dishes using indexed MongoDB queries."""

from __future__ import annotations

import re
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.database.collections import DISHES_COLLECTION, RESTAURANTS_COLLECTION


class RestaurantRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.restaurants = db[RESTAURANTS_COLLECTION]
        self.dishes = db[DISHES_COLLECTION]

    async def search_restaurants(
        self,
        *,
        q: str | None = None,
        city: str | None = None,
        cuisine: str | None = None,
        min_rating: float | None = None,
        is_open: bool | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        query: dict[str, Any] = {}
        if city:
            query["city"] = {"$regex": f"^{re.escape(city.strip())}$", "$options": "i"}
        if cuisine:
            query["cuisine"] = {"$regex": f"^{re.escape(cuisine.strip())}$", "$options": "i"}
        if min_rating is not None:
            query["rating"] = {"$gte": min_rating}
        if is_open is not None:
            query["is_open"] = is_open
        if q:
            escaped = re.escape(q.strip())
            query["$or"] = [
                {"name": {"$regex": escaped, "$options": "i"}},
                {"cuisine": {"$regex": escaped, "$options": "i"}},
            ]

        total = await self.restaurants.count_documents(query)
        cursor = (
            self.restaurants.find(query)
            .sort([("rating", DESCENDING), ("id", ASCENDING)])
            .skip(offset)
            .limit(limit)
        )
        items = await cursor.to_list(length=limit)
        return items, total

    async def get_restaurant(self, restaurant_id: str) -> dict[str, Any] | None:
        return await self.restaurants.find_one({"id": restaurant_id})

    async def get_menu(
        self,
        restaurant_id: str,
        *,
        veg_type: str | None = None,
        jain_friendly: bool | None = None,
        max_spice: int | None = None,
        max_price: float | None = None,
        exclude_allergens: list[str] | None = None,
        available_only: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        query: dict[str, Any] = {"restaurant_id": restaurant_id}
        if veg_type:
            query["veg_type"] = veg_type.strip().lower()
        if jain_friendly is not None:
            query["jain_friendly"] = jain_friendly
        if max_spice is not None:
            query["spice_level"] = {"$lte": max_spice}
        if max_price is not None:
            query["price"] = {"$lte": max_price}
        if exclude_allergens:
            query["allergens"] = {"$nin": exclude_allergens}
        if available_only is True:
            query["availability"] = {"$ne": False}

        total = await self.dishes.count_documents(query)
        cursor = (
            self.dishes.find(query)
            .sort([("rating", DESCENDING), ("id", ASCENDING)])
            .skip(offset)
            .limit(limit)
        )
        items = await cursor.to_list(length=limit)
        return items, total

    async def get_dish(self, dish_id: str) -> dict[str, Any] | None:
        return await self.dishes.find_one({"id": dish_id})
