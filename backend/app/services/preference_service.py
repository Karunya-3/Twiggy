"""Preference memory service extracting insights strictly from DELIVERED orders."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.repositories.preference_repo import PreferenceRepository
from app.repositories.restaurant_repo import RestaurantRepository


def _order_time_bucket(dt: datetime) -> str:
    hour = dt.hour
    if 6 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 16 <= hour < 19:
        return "snack"
    if 19 <= hour < 23:
        return "dinner"
    return "late_night"


class PreferenceService:
    """Updates and retrieves user_preferences strictly from DELIVERED orders."""

    def __init__(
        self,
        pref_repo: PreferenceRepository,
        restaurant_repo: RestaurantRepository,
    ) -> None:
        self.pref_repo = pref_repo
        self.restaurant_repo = restaurant_repo

    async def get_preferences(self, user_id: str) -> dict[str, Any]:
        doc = await self.pref_repo.get_by_user_id(user_id)
        if doc is None:
            return {
                "user_id": user_id,
                "frequently_ordered_dishes": [],
                "favourite_restaurants": [],
                "cuisine_preferences": {},
                "spice_preferences": {},
                "typical_order_budget": 0.0,
                "preferred_order_times": {},
                "frequently_ordered_combinations": [],
                "total_completed_orders": 0,
                "last_updated": None,
            }
        doc.pop("_id", None)
        doc.pop("processed_order_ids", None)
        return doc

    async def record_delivered_order(self, order: dict[str, Any]) -> dict[str, Any] | None:
        """Extract preference stats ONLY when order.status == 'DELIVERED'."""
        if order.get("status") != "DELIVERED":
            return None

        user_id = str(order["user_id"])
        order_id = str(order["order_id"])

        existing = await self.pref_repo.get_by_user_id(user_id) or {}
        processed_ids = list(existing.get("processed_order_ids") or [])
        if order_id in processed_ids:
            return existing

        # Accumulate dish counts
        dish_counts: dict[str, dict[str, Any]] = {
            d["dish_id"]: dict(d)
            for d in (existing.get("frequently_ordered_dishes") or [])
        }
        rest_counts: dict[str, dict[str, Any]] = {
            r["restaurant_id"]: dict(r)
            for r in (existing.get("favourite_restaurants") or [])
        }
        cuisine_prefs: dict[str, int] = dict(existing.get("cuisine_preferences") or {})
        spice_prefs: dict[str, int] = dict(existing.get("spice_preferences") or {})
        time_prefs: dict[str, int] = dict(existing.get("preferred_order_times") or {})
        combo_counts: dict[str, dict[str, Any]] = {
            "|".join(sorted(c["dishes"])): dict(c)
            for c in (existing.get("frequently_ordered_combinations") or [])
        }

        items = list(order.get("items") or [])
        seen_rests_in_order: set[str] = set()
        dish_names_in_order: list[str] = []

        for item in items:
            did = str(item["dish_id"])
            dname = str(item["dish_name"])
            qty = int(item.get("quantity", 1))
            dish_names_in_order.append(dname)

            if did not in dish_counts:
                dish_counts[did] = {"dish_id": did, "dish_name": dname, "count": 0}
            dish_counts[did]["count"] += qty

            dish_doc = await self.restaurant_repo.get_dish(did)
            if dish_doc is not None:
                sp = str(dish_doc.get("spice_level", 0))
                spice_prefs[sp] = spice_prefs.get(sp, 0) + qty

            rid = str(item.get("restaurant_id") or order.get("restaurant_id") or "")
            if rid and rid not in seen_rests_in_order:
                seen_rests_in_order.add(rid)
                rest_doc = await self.restaurant_repo.get_restaurant(rid)
                rname = str(rest_doc["name"]) if rest_doc else rid
                cuisine = str(rest_doc["cuisine"]) if rest_doc else "Unknown"
                if rid not in rest_counts:
                    rest_counts[rid] = {
                        "restaurant_id": rid,
                        "restaurant_name": rname,
                        "cuisine": cuisine,
                        "count": 0,
                    }
                rest_counts[rid]["count"] += 1
                cuisine_prefs[cuisine] = cuisine_prefs.get(cuisine, 0) + 1

        if len(set(dish_names_in_order)) >= 2:
            unique_sorted = sorted(set(dish_names_in_order))
            key = "|".join(unique_sorted)
            if key not in combo_counts:
                combo_counts[key] = {"dishes": unique_sorted, "count": 0}
            combo_counts[key]["count"] += 1

        created_at = order.get("created_at") or datetime.now(timezone.utc)
        if isinstance(created_at, datetime):
            bucket = _order_time_bucket(created_at)
            time_prefs[bucket] = time_prefs.get(bucket, 0) + 1

        prev_total_orders = int(existing.get("total_completed_orders", 0))
        prev_avg_budget = float(existing.get("typical_order_budget", 0.0))
        order_total = float(order.get("total_price", 0.0))
        new_total_orders = prev_total_orders + 1
        new_avg_budget = round(
            ((prev_avg_budget * prev_total_orders) + order_total) / new_total_orders, 2
        )

        processed_ids.append(order_id)
        now = datetime.now(timezone.utc)

        updated_doc = {
            "user_id": user_id,
            "frequently_ordered_dishes": sorted(
                dish_counts.values(), key=lambda x: x["count"], reverse=True
            ),
            "favourite_restaurants": sorted(
                rest_counts.values(), key=lambda x: x["count"], reverse=True
            ),
            "cuisine_preferences": cuisine_prefs,
            "spice_preferences": spice_prefs,
            "typical_order_budget": new_avg_budget,
            "preferred_order_times": time_prefs,
            "frequently_ordered_combinations": sorted(
                combo_counts.values(), key=lambda x: x["count"], reverse=True
            ),
            "total_completed_orders": new_total_orders,
            "processed_order_ids": processed_ids[-200:],
            "last_updated": now,
        }
        return await self.pref_repo.upsert_preferences(user_id, updated_doc)
