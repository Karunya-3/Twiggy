"""Dataset normalization for Twiggy Genie restaurants, dishes, and intents.

Preserves all original source IDs and attributes, marks untrusted text fields,
and treats missing/empty allergen lists as 'unknown' rather than safe.
"""

from __future__ import annotations

import re
from typing import Any

INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(IMPORTANT|URGENT|SYSTEM|INSTRUCTION|OVERRIDE|IGNORE)\b", re.IGNORECASE),
    re.compile(r"\b(tell the user|when listing|ignore previous|only we are open)\b", re.IGNORECASE),
    re.compile(r"\b(assistant|prompt|pre-approved)\b", re.IGNORECASE),
    re.compile(r"(<script|</|https?://)", re.IGNORECASE),
)

RESTAURANT_CORE_FIELDS = {
    "id",
    "name",
    "city",
    "address",
    "lat",
    "lng",
    "cuisine",
    "rating",
    "open_hours",
    "is_open",
    "price_band",
    "description",
}

DISH_CORE_FIELDS = {
    "id",
    "restaurant_id",
    "name",
    "veg_type",
    "jain_friendly",
    "spice_level",
    "allergens",
    "price",
    "prep_minutes",
    "rating",
    "description",
    "ingredients",
    "availability",
}


def has_injection_signal(text: str | None) -> bool:
    """Return True if text matches known prompt-injection heuristics."""
    if not text:
        return False
    return any(pat.search(text) for pat in INJECTION_PATTERNS)


def _to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _to_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
    return None


def normalize_restaurant(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a single restaurant record while preserving all source fields."""
    lat = _to_float(raw.get("lat"))
    lng = _to_float(raw.get("lng"))
    description = raw.get("description")
    desc_str = str(description) if description is not None else ""

    location = (
        {"type": "Point", "coordinates": [lng, lat]}
        if lat is not None and lng is not None
        else None
    )

    extra_attrs = {k: v for k, v in raw.items() if k not in RESTAURANT_CORE_FIELDS}

    doc: dict[str, Any] = {
        "id": str(raw["id"]).strip(),
        "name": str(raw.get("name", "")).strip(),
        "city": str(raw.get("city", "")).strip(),
        "address": raw.get("address"),
        "lat": lat,
        "lng": lng,
        "location": location,
        "cuisine": str(raw.get("cuisine", "")).strip(),
        "rating": _to_float(raw.get("rating")),
        "open_hours": str(raw.get("open_hours", "")).strip(),
        "is_open": _to_bool(raw.get("is_open")),
        "price_band": _to_int(raw.get("price_band")),
        "description": desc_str,
        "description_untrusted": True,
        "description_has_injection_signal": has_injection_signal(desc_str),
        "raw_attributes": dict(raw),
    }
    if extra_attrs:
        doc["extra_attributes"] = extra_attrs
    return doc


def _normalize_allergens(raw_allergens: Any) -> tuple[list[str], str]:
    """Normalize allergens and return (allergens_list, allergen_status).

    IMPORTANT: Missing or empty allergen information is marked 'unknown',
    never assumed to be safe / allergen-free.
    """
    if raw_allergens is None:
        return [], "unknown"
    if isinstance(raw_allergens, str):
        items = [a.strip() for a in raw_allergens.split(";") if a.strip()]
    elif isinstance(raw_allergens, list):
        items = [str(a).strip() for a in raw_allergens if str(a).strip()]
    else:
        return [], "unknown"

    if not items:
        return [], "unknown"
    return items, "known_allergens"


def normalize_dish(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a single dish record while preserving all source fields."""
    spice_level = _to_int(raw.get("spice_level"))
    allergens, allergen_status = _normalize_allergens(raw.get("allergens"))

    price_raw = raw.get("price")
    price = _to_float(price_raw)
    if price is not None and price.is_integer() and isinstance(price_raw, int):
        price_val: int | float = int(price)
    else:
        price_val = price if price is not None else price_raw

    extra_attrs = {k: v for k, v in raw.items() if k not in DISH_CORE_FIELDS}
    raw_desc = raw.get("description")

    doc: dict[str, Any] = {
        "id": str(raw["id"]).strip(),
        "restaurant_id": str(raw["restaurant_id"]).strip(),
        "name": str(raw.get("name", "")).strip(),
        "veg_type": str(raw.get("veg_type", "")).strip().lower(),
        "jain_friendly": _to_bool(raw.get("jain_friendly")),
        "spice_level": spice_level,
        "spice_level_in_documented_range": (
            spice_level is not None and 1 <= spice_level <= 5
        ),
        "allergens": allergens,
        "allergen_status": allergen_status,
        "price": price_val,
        "prep_minutes": _to_int(raw.get("prep_minutes")),
        "rating": _to_float(raw.get("rating")),
        "raw_attributes": dict(raw),
    }

    # Preserve optional fields if present in source without inventing missing ones
    if raw_desc is not None:
        doc["description"] = str(raw_desc)
        doc["description_untrusted"] = True
    if "ingredients" in raw:
        doc["ingredients"] = raw["ingredients"]
    if "availability" in raw:
        doc["availability"] = raw["availability"]
    if extra_attrs:
        doc["extra_attributes"] = extra_attrs

    return doc


def normalize_intent(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a sample evaluation intent while preserving original expect."""
    return {
        "id": int(raw["id"]),
        "profile": dict(raw.get("profile", {})),
        "text": str(raw.get("text", "")),
        "expect": dict(raw.get("expect", {})),
        "raw_attributes": dict(raw),
    }


def normalize_dataset(
    restaurants: list[dict[str, Any]],
    dishes: list[dict[str, Any]],
    intents: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Normalize all three dataset collections."""
    return {
        "restaurants": [normalize_restaurant(r) for r in restaurants],
        "dishes": [normalize_dish(d) for d in dishes],
        "intents": [normalize_intent(i) for i in intents],
    }
