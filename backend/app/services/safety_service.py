"""Deterministic safety validation for diet, allergens, availability, and budget."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.schemas.auth import normalize_allergen_list


@dataclass(frozen=True)
class SafetyResult:
    allowed: bool
    reasons: list[str] = field(default_factory=list)


def check_diet_compatibility(user_diet: str, dish: dict[str, Any]) -> list[str]:
    """Enforce deterministic dietary rules without inferring missing ingredients."""
    reasons: list[str] = []
    veg_type = str(dish.get("veg_type", "")).strip().lower()
    jain_friendly = bool(dish.get("jain_friendly", False))
    diet = user_diet.strip().lower()

    if diet == "veg":
        if veg_type != "veg":
            reasons.append(f"Dietary restriction 'veg' excludes '{veg_type}' dishes.")
    elif diet == "jain":
        if not jain_friendly or veg_type != "veg":
            reasons.append("Dietary restriction 'jain' requires explicit jain_friendly=true vegetarian dishes.")
    elif diet == "eggetarian":
        if veg_type not in {"veg", "egg"}:
            reasons.append(f"Dietary restriction 'eggetarian' excludes '{veg_type}' dishes.")
    elif diet == "nonveg":
        if veg_type not in {"veg", "egg", "nonveg"}:
            reasons.append(f"Unknown dish diet classification '{veg_type}'.")
    else:
        reasons.append(f"Unsupported user diet '{user_diet}'.")
    return reasons


def check_allergen_compatibility(
    user_allergens: list[str], dish: dict[str, Any]
) -> list[str]:
    """Enforce allergen safety:

    - Known allergen present -> reject.
    - Allergen information unknown when user has allergen restrictions -> block ordering.
    - Known safe -> allow.
    """
    normalized_user = set(normalize_allergen_list(user_allergens))
    if not normalized_user:
        return []

    raw_allergens = dish.get("allergens")
    allergen_status = dish.get("allergen_status")
    if allergen_status is None:
        allergen_status = "known_allergens" if raw_allergens else "unknown"

    if allergen_status != "known_allergens" or not isinstance(raw_allergens, list) or len(raw_allergens) == 0:
        return [
            "Allergen information for this dish is unknown or incomplete; cannot confirm safe for your allergen profile."
        ]

    dish_allergens = set(normalize_allergen_list([str(a) for a in raw_allergens]))
    overlap = sorted(normalized_user & dish_allergens)
    if overlap:
        return [f"Dish contains restricted allergen(s): {', '.join(overlap)}."]
    return []


def validate_dish_for_user(
    *,
    user: dict[str, Any],
    restaurant: dict[str, Any] | None,
    dish: dict[str, Any] | None,
) -> SafetyResult:
    """Validate restaurant availability, dish availability, diet, and allergens."""
    reasons: list[str] = []

    if restaurant is None:
        return SafetyResult(allowed=False, reasons=["Restaurant not found."])
    if restaurant.get("is_open") is not True:
        reasons.append("Restaurant is currently closed.")

    if dish is None:
        return SafetyResult(allowed=False, reasons=["Dish not found."])
    if dish.get("availability") is False:
        reasons.append("Dish is currently unavailable.")

    price = dish.get("price")
    if not isinstance(price, (int, float)) or isinstance(price, bool) or price < 0:
        reasons.append("Dish has an invalid price.")

    reasons.extend(check_diet_compatibility(str(user.get("diet", "veg")), dish))
    reasons.extend(check_allergen_compatibility(list(user.get("allergens", [])), dish))

    return SafetyResult(allowed=len(reasons) == 0, reasons=reasons)


def validate_budget(user: dict[str, Any], total_price: float) -> list[str]:
    """Validate total price against the user's saved default_budget if set."""
    budget = user.get("default_budget")
    if budget is not None and total_price > float(budget):
        return [f"Order total ({total_price:.2f}) exceeds your budget ({float(budget):.2f})."]
    return []
