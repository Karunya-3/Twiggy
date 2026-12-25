"""Dataset validation for Twiggy Genie JSON/CSV sources and normalized records.

Reads both JSON and CSV files, compares them, prefers the authoritative JSON
source documented in the dataset README, and reports all integrity issues
without silently fixing ambiguous data.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.data.inspect_dataset import (
    EXPECTED_VEG_TYPES,
    compare_dishes_json_csv,
    compare_restaurants_json_csv,
    find_dataset_files,
)

REQUIRED_RESTAURANT_FIELDS = (
    "id",
    "name",
    "city",
    "cuisine",
    "description",
    "lat",
    "lng",
    "rating",
    "open_hours",
    "is_open",
    "price_band",
)

REQUIRED_DISH_FIELDS = (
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
)


def load_authoritative_sources(extracted_dir: Path) -> dict[str, Any]:
    """Load JSON and CSV files, compare them, and return authoritative JSON records."""
    discovered = find_dataset_files(extracted_dir)
    if not discovered["restaurant_json"] or not discovered["dish_json"] or not discovered["intents_json"]:
        raise FileNotFoundError(f"Required JSON dataset files missing under {extracted_dir}")

    restaurants = json.loads(discovered["restaurant_json"].read_text(encoding="utf-8"))
    dishes = json.loads(discovered["dish_json"].read_text(encoding="utf-8"))
    intents = json.loads(discovered["intents_json"].read_text(encoding="utf-8"))

    rest_cmp = (
        compare_restaurants_json_csv(restaurants, discovered["restaurant_csv"])
        if discovered["restaurant_csv"]
        else None
    )
    dish_cmp = (
        compare_dishes_json_csv(dishes, discovered["dish_csv"])
        if discovered["dish_csv"]
        else None
    )

    return {
        "restaurants": restaurants,
        "dishes": dishes,
        "intents": intents,
        "json_csv_comparison": {
            "restaurants": rest_cmp,
            "dishes": dish_cmp,
        },
    }


def validate_dataset(
    restaurants: list[dict[str, Any]],
    dishes: list[dict[str, Any]],
    intents: list[dict[str, Any]],
    json_csv_comparison: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate dataset integrity and return a detailed validation report."""
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    # 1. JSON vs CSV parity check
    if json_csv_comparison:
        for kind in ("restaurants", "dishes"):
            cmp_res = json_csv_comparison.get(kind)
            if cmp_res and (
                cmp_res["field_mismatches_count"] > 0
                or cmp_res["only_in_json"]
                or cmp_res["only_in_csv"]
            ):
                errors.append({"type": f"{kind}_json_csv_mismatch", "details": cmp_res})

    # 2. Restaurant validation
    rest_id_counts = Counter(r.get("id") for r in restaurants if r.get("id"))
    dup_rest_ids = sorted(k for k, v in rest_id_counts.items() if v > 1)
    if dup_rest_ids:
        errors.append({"type": "duplicate_restaurant_ids", "ids": dup_rest_ids})

    missing_rest_fields: list[dict[str, Any]] = []
    invalid_rest_ratings: list[dict[str, Any]] = []
    invalid_rest_availability: list[dict[str, Any]] = []
    valid_restaurant_ids: set[str] = set()

    for idx, r in enumerate(restaurants):
        rid = r.get("id")
        if rid:
            valid_restaurant_ids.add(str(rid))
        missing = [f for f in REQUIRED_RESTAURANT_FIELDS if f not in r or r[f] is None or r[f] == ""]
        if missing:
            missing_rest_fields.append({"index": idx, "id": rid, "missing_fields": missing})

        rating = r.get("rating")
        if not isinstance(rating, (int, float)) or isinstance(rating, bool) or not (0 <= rating <= 5):
            invalid_rest_ratings.append({"id": rid, "rating": rating})

        if not isinstance(r.get("is_open"), bool):
            invalid_rest_availability.append({"id": rid, "is_open": r.get("is_open")})

    if missing_rest_fields:
        errors.append({"type": "missing_restaurant_fields", "records": missing_rest_fields})
    if invalid_rest_ratings:
        errors.append({"type": "invalid_restaurant_ratings", "records": invalid_rest_ratings})
    if invalid_rest_availability:
        errors.append({"type": "invalid_restaurant_availability", "records": invalid_rest_availability})

    # 3. Dish validation
    dish_id_counts = Counter(d.get("id") for d in dishes if d.get("id"))
    dup_dish_ids = sorted(k for k, v in dish_id_counts.items() if v > 1)
    if dup_dish_ids:
        errors.append({"type": "duplicate_dish_ids", "ids": dup_dish_ids})

    missing_dish_fields: list[dict[str, Any]] = []
    unresolved_restaurant_refs: list[dict[str, Any]] = []
    invalid_prices: list[dict[str, Any]] = []
    invalid_dish_ratings: list[dict[str, Any]] = []
    invalid_diet_classifications: list[dict[str, Any]] = []
    invalid_prep_times: list[dict[str, Any]] = []
    out_of_range_spice: list[dict[str, Any]] = []
    unknown_allergen_count = 0
    known_allergen_count = 0

    for idx, d in enumerate(dishes):
        did = d.get("id")
        missing = [f for f in REQUIRED_DISH_FIELDS if f not in d or d[f] is None]
        if missing:
            missing_dish_fields.append({"index": idx, "id": did, "missing_fields": missing})

        rid = d.get("restaurant_id")
        if not rid or str(rid) not in valid_restaurant_ids:
            unresolved_restaurant_refs.append({"id": did, "restaurant_id": rid})

        price = d.get("price")
        if not isinstance(price, (int, float)) or isinstance(price, bool) or price < 0:
            invalid_prices.append({"id": did, "price": price})

        rating = d.get("rating")
        if not isinstance(rating, (int, float)) or isinstance(rating, bool) or not (0 <= rating <= 5):
            invalid_dish_ratings.append({"id": did, "rating": rating})

        veg_type = d.get("veg_type")
        jain = d.get("jain_friendly")
        if veg_type not in EXPECTED_VEG_TYPES or not isinstance(jain, bool):
            invalid_diet_classifications.append(
                {"id": did, "veg_type": veg_type, "jain_friendly": jain}
            )

        prep = d.get("prep_minutes")
        if not isinstance(prep, (int, float)) or isinstance(prep, bool) or prep <= 0 or prep > 240:
            invalid_prep_times.append({"id": did, "prep_minutes": prep})

        spice = d.get("spice_level")
        if not isinstance(spice, int) or isinstance(spice, bool) or not (1 <= spice <= 5):
            out_of_range_spice.append({"id": did, "spice_level": spice})

        allergens = d.get("allergens")
        if not isinstance(allergens, list) or len(allergens) == 0:
            unknown_allergen_count += 1
        else:
            known_allergen_count += 1

    if missing_dish_fields:
        errors.append({"type": "missing_dish_fields", "records": missing_dish_fields})
    if unresolved_restaurant_refs:
        errors.append({"type": "unresolved_restaurant_references", "records": unresolved_restaurant_refs})
    if invalid_prices:
        errors.append({"type": "invalid_prices", "records": invalid_prices})
    if invalid_dish_ratings:
        errors.append({"type": "invalid_dish_ratings", "records": invalid_dish_ratings})
    if invalid_diet_classifications:
        errors.append({"type": "invalid_diet_classifications", "records": invalid_diet_classifications})
    if invalid_prep_times:
        errors.append({"type": "invalid_prep_times", "records": invalid_prep_times})

    if out_of_range_spice:
        warnings.append(
            {
                "type": "spice_level_outside_documented_range_1_to_5",
                "count": len(out_of_range_spice),
                "sample": out_of_range_spice[:10],
            }
        )
    if unknown_allergen_count > 0:
        warnings.append(
            {
                "type": "dishes_with_unknown_or_empty_allergen_list",
                "count": unknown_allergen_count,
                "note": "Marked allergen_status='unknown'; never assumed allergen-free.",
            }
        )

    # 4. Intent validation
    intent_ids = Counter(i.get("id") for i in intents if i.get("id") is not None)
    dup_intent_ids = sorted(k for k, v in intent_ids.items() if v > 1)
    if dup_intent_ids:
        errors.append({"type": "duplicate_intent_ids", "ids": dup_intent_ids})

    return {
        "is_valid": len(errors) == 0,
        "counts": {
            "restaurants": len(restaurants),
            "dishes": len(dishes),
            "intents": len(intents),
        },
        "duplicates": {
            "restaurants": dup_rest_ids,
            "dishes": dup_dish_ids,
            "intents": dup_intent_ids,
        },
        "missing_fields": {
            "restaurants": len(missing_rest_fields),
            "dishes": len(missing_dish_fields),
        },
        "unresolved_restaurant_references": len(unresolved_restaurant_refs),
        "allergen_metadata_quality": {
            "known_allergens": known_allergen_count,
            "unknown_or_empty": unknown_allergen_count,
        },
        "errors": errors,
        "warnings": warnings,
    }
