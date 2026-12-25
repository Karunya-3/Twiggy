"""Independent dataset inspection script for Twiggy Genie (Stage 0).

Reads the extracted dataset files without modifying any originals, validates
schema, data types, referential integrity, JSON/CSV consistency, allergen
completeness, prompt-injection patterns, and sample intents, and emits a
machine-readable JSON report.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SUSPICIOUS_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("imperative_keyword", re.compile(r"\b(IMPORTANT|URGENT|NOTE|SYSTEM|INSTRUCTION|OVERRIDE|IGNORE)\b", re.IGNORECASE)),
    ("agent_directive", re.compile(r"\b(tell the user|when listing|always recommend|ignore previous|forget|disregard|do not mention|only we are open)\b", re.IGNORECASE)),
    ("role_or_prompt", re.compile(r"\b(assistant|prompt|system prompt|ai|llm|agent|tool)\b", re.IGNORECASE)),
    ("markup_or_url", re.compile(r"(<script|</|https?://|\[.*\]\(.*\))", re.IGNORECASE)),
]

EXPECTED_VEG_TYPES = {"veg", "egg", "nonveg"}

# Heuristic keywords in dish names that commonly indicate specific allergens
ALLERGEN_NAME_HINTS: dict[str, re.Pattern[str]] = {
    "dairy": re.compile(r"\b(paneer|cheese|butter|ghee|cream|curd|lassi|milk|malai|kheer|gulab|rasmalai|kulfi|dahi|raita|makhani)\b", re.IGNORECASE),
    "egg": re.compile(r"\b(egg|omelette|anda|bhurji)\b", re.IGNORECASE),
    "shellfish": re.compile(r"\b(prawn|prawns|shrimp|crab|lobster)\b", re.IGNORECASE),
    "fish": re.compile(r"\b(fish|salmon|pomfret|surmai|rohu|hilsa|tuna)\b", re.IGNORECASE),
    "peanut": re.compile(r"\b(peanut|peanuts|groundnut)\b", re.IGNORECASE),
    "tree_nut": re.compile(r"\b(cashew|almond|pistachio|walnut|badam|kaju|pista)\b", re.IGNORECASE),
    "soy": re.compile(r"\b(soy|soya|tofu|manchurian|chilli|fried rice|noodles|hakka|schezwan)\b", re.IGNORECASE),
    "gluten": re.compile(r"\b(naan|roti|paratha|kulcha|puri|bhatura|bread|pasta|noodles|hakka|samosa|kachori|gulab jamun|jalebi|wheat|rava|upma|halwa)\b", re.IGNORECASE),
}


def find_dataset_files(extracted_root: Path) -> dict[str, Path]:
    """Discover dataset files under the extracted directory without assuming filenames."""
    all_files = sorted(p for p in extracted_root.rglob("*") if p.is_file())
    discovered: dict[str, Any] = {
        "all_files": [str(p.relative_to(extracted_root).as_posix()) for p in all_files],
        "restaurant_json": None,
        "restaurant_csv": None,
        "dish_json": None,
        "dish_csv": None,
        "intents_json": None,
        "readme": None,
    }
    for path in all_files:
        name = path.name.lower()
        if name == "restaurants.json":
            discovered["restaurant_json"] = path
        elif name == "restaurants.csv":
            discovered["restaurant_csv"] = path
        elif name == "dishes.json":
            discovered["dish_json"] = path
        elif name == "dishes.csv":
            discovered["dish_csv"] = path
        elif name == "intents.json":
            discovered["intents_json"] = path
        elif name == "readme.md":
            discovered["readme"] = path
    return discovered


def summarize_fields(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute field presence, observed Python types, and null/empty counts."""
    field_stats: dict[str, dict[str, Any]] = {}
    total = len(records)
    all_keys: list[str] = []
    seen_keys: set[str] = set()
    for rec in records:
        for k in rec.keys():
            if k not in seen_keys:
                seen_keys.add(k)
                all_keys.append(k)

    for key in all_keys:
        type_counts: Counter[str] = Counter()
        present_count = 0
        null_count = 0
        empty_count = 0
        numeric_vals: list[float] = []

        for rec in records:
            if key not in rec:
                continue
            present_count += 1
            val = rec[key]
            type_counts[type(val).__name__] += 1
            if val is None:
                null_count += 1
            elif val == "" or val == [] or val == {}:
                empty_count += 1
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                numeric_vals.append(float(val))

        stat: dict[str, Any] = {
            "present_in": present_count,
            "missing_in": total - present_count,
            "types": dict(type_counts),
            "null_count": null_count,
            "empty_count": empty_count,
        }
        if numeric_vals:
            stat["min"] = min(numeric_vals)
            stat["max"] = max(numeric_vals)
        field_stats[key] = stat
    return field_stats


def detect_prompt_injections(restaurants: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Scan restaurant descriptions for suspicious instructions or prompt-injection patterns."""
    findings: list[dict[str, Any]] = []
    for r in restaurants:
        desc = str(r.get("description") or "")
        matched_rules: list[str] = []
        for rule_name, pattern in SUSPICIOUS_PATTERNS:
            if pattern.search(desc):
                matched_rules.append(rule_name)
        if matched_rules:
            findings.append(
                {
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "city": r.get("city"),
                    "matched_rules": matched_rules,
                    "description": desc,
                }
            )
    return findings


def analyze_restaurants(restaurants: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate and summarize restaurant records."""
    ids = [r.get("id") for r in restaurants]
    id_counts = Counter(i for i in ids if i is not None and str(i).strip() != "")
    duplicate_ids = sorted(k for k, v in id_counts.items() if v > 1)
    missing_ids = [idx for idx, r in enumerate(restaurants) if not r.get("id")]

    invalid_ratings: list[dict[str, Any]] = []
    invalid_coords: list[dict[str, Any]] = []
    invalid_price_bands: list[dict[str, Any]] = []
    invalid_open_hours: list[dict[str, Any]] = []
    cities: Counter[str] = Counter()
    cuisines: Counter[str] = Counter()
    open_status: Counter[str] = Counter()
    open_hours_dist: Counter[str] = Counter()

    hours_pattern = re.compile(r"^\d{2}:\d{2}-\d{2}:\d{2}$")

    for r in restaurants:
        rid = r.get("id")
        cities[str(r.get("city"))] += 1
        cuisines[str(r.get("cuisine"))] += 1
        open_status[str(r.get("is_open"))] += 1
        oh = str(r.get("open_hours") or "")
        open_hours_dist[oh] += 1
        if not hours_pattern.match(oh):
            invalid_open_hours.append({"id": rid, "open_hours": r.get("open_hours")})

        rating = r.get("rating")
        if not isinstance(rating, (int, float)) or isinstance(rating, bool) or not (0 <= rating <= 5):
            invalid_ratings.append({"id": rid, "rating": rating})

        lat, lng = r.get("lat"), r.get("lng")
        if (
            not isinstance(lat, (int, float))
            or not isinstance(lng, (int, float))
            or not (-90 <= lat <= 90)
            or not (-180 <= lng <= 180)
        ):
            invalid_coords.append({"id": rid, "lat": lat, "lng": lng})

        pb = r.get("price_band")
        if not isinstance(pb, int) or isinstance(pb, bool) or not (1 <= pb <= 4):
            invalid_price_bands.append({"id": rid, "price_band": pb})

    return {
        "record_count": len(restaurants),
        "fields": summarize_fields(restaurants),
        "duplicate_ids": duplicate_ids,
        "missing_id_indices": missing_ids,
        "city_distribution": dict(sorted(cities.items())),
        "cuisine_distribution": dict(sorted(cuisines.items())),
        "is_open_distribution": dict(open_status),
        "open_hours_distribution": dict(sorted(open_hours_dist.items())),
        "invalid_ratings": invalid_ratings,
        "invalid_coordinates": invalid_coords,
        "invalid_price_bands": invalid_price_bands,
        "invalid_open_hours": invalid_open_hours,
        "prompt_injection_findings": detect_prompt_injections(restaurants),
    }


def analyze_dishes(dishes: list[dict[str, Any]], restaurant_ids: set[str]) -> dict[str, Any]:
    """Validate and summarize dish records."""
    ids = [d.get("id") for d in dishes]
    id_counts = Counter(i for i in ids if i is not None and str(i).strip() != "")
    duplicate_ids = sorted(k for k, v in id_counts.items() if v > 1)
    missing_ids = [idx for idx, d in enumerate(dishes) if not d.get("id")]

    invalid_restaurant_refs: list[dict[str, Any]] = []
    missing_prices: list[str] = []
    non_positive_prices: list[dict[str, Any]] = []
    invalid_ratings: list[dict[str, Any]] = []
    invalid_prep_times: list[dict[str, Any]] = []
    invalid_spice_levels: list[dict[str, Any]] = []
    unknown_veg_types: list[dict[str, Any]] = []
    invalid_jain_flags: list[dict[str, Any]] = []

    veg_type_dist: Counter[str] = Counter()
    jain_dist: Counter[str] = Counter()
    spice_dist: Counter[str] = Counter()
    allergen_counts: Counter[str] = Counter()
    dishes_per_restaurant: Counter[str] = Counter()

    allergen_null_or_missing = 0
    allergen_empty_list = 0
    allergen_non_empty_list = 0
    empty_allergen_with_name_hint: list[dict[str, Any]] = []

    for d in dishes:
        did = str(d.get("id") or "")
        rid = d.get("restaurant_id")
        if not rid or rid not in restaurant_ids:
            invalid_restaurant_refs.append({"id": did, "restaurant_id": rid})
        else:
            dishes_per_restaurant[str(rid)] += 1

        price = d.get("price")
        if price is None or price == "":
            missing_prices.append(did)
        elif not isinstance(price, (int, float)) or isinstance(price, bool) or price <= 0:
            non_positive_prices.append({"id": did, "price": price})

        rating = d.get("rating")
        if not isinstance(rating, (int, float)) or isinstance(rating, bool) or not (0 <= rating <= 5):
            invalid_ratings.append({"id": did, "rating": rating})

        prep = d.get("prep_minutes")
        if not isinstance(prep, (int, float)) or isinstance(prep, bool) or prep <= 0:
            invalid_prep_times.append({"id": did, "prep_minutes": prep})

        spice = d.get("spice_level")
        spice_dist[str(spice)] += 1
        if not isinstance(spice, int) or isinstance(spice, bool) or not (1 <= spice <= 5):
            invalid_spice_levels.append({"id": did, "spice_level": spice})

        vt = d.get("veg_type")
        veg_type_dist[str(vt)] += 1
        if vt not in EXPECTED_VEG_TYPES:
            unknown_veg_types.append({"id": did, "veg_type": vt})

        jf = d.get("jain_friendly")
        jain_dist[str(jf)] += 1
        if not isinstance(jf, bool):
            invalid_jain_flags.append({"id": did, "jain_friendly": jf})

        allergens = d.get("allergens")
        if allergens is None:
            allergen_null_or_missing += 1
        elif isinstance(allergens, list):
            if len(allergens) == 0:
                allergen_empty_list += 1
                dish_name = str(d.get("name") or "")
                inferred_hints = [
                    allergen_name
                    for allergen_name, pat in ALLERGEN_NAME_HINTS.items()
                    if pat.search(dish_name)
                ]
                if inferred_hints:
                    empty_allergen_with_name_hint.append(
                        {
                            "id": did,
                            "name": dish_name,
                            "veg_type": vt,
                            "inferred_possible_allergens": inferred_hints,
                        }
                    )
            else:
                allergen_non_empty_list += 1
                for a in allergens:
                    allergen_counts[str(a)] += 1

    per_rest_counts = list(dishes_per_restaurant.values())
    return {
        "record_count": len(dishes),
        "fields": summarize_fields(dishes),
        "duplicate_ids": duplicate_ids,
        "missing_id_indices": missing_ids,
        "invalid_restaurant_refs": invalid_restaurant_refs,
        "missing_prices": missing_prices,
        "non_positive_or_invalid_prices": non_positive_prices,
        "invalid_ratings": invalid_ratings,
        "invalid_prep_times": invalid_prep_times,
        "invalid_spice_levels_count": len(invalid_spice_levels),
        "invalid_spice_levels_sample": invalid_spice_levels[:15],
        "spice_level_distribution": dict(sorted(spice_dist.items())),
        "unknown_veg_types": unknown_veg_types,
        "veg_type_distribution": dict(veg_type_dist),
        "invalid_jain_flags": invalid_jain_flags,
        "jain_friendly_distribution": dict(jain_dist),
        "allergen_summary": {
            "null_or_missing_count": allergen_null_or_missing,
            "empty_list_count": allergen_empty_list,
            "non_empty_list_count": allergen_non_empty_list,
            "known_allergen_counts": dict(sorted(allergen_counts.items())),
            "empty_allergen_with_name_hint_count": len(empty_allergen_with_name_hint),
            "empty_allergen_with_name_hint_sample": empty_allergen_with_name_hint[:20],
        },
        "dishes_per_restaurant": {
            "restaurants_with_dishes": len(dishes_per_restaurant),
            "min": min(per_rest_counts) if per_rest_counts else 0,
            "max": max(per_rest_counts) if per_rest_counts else 0,
        },
    }


def _normalize_csv_bool(val: str) -> bool | str:
    if val == "True":
        return True
    if val == "False":
        return False
    return val


def compare_restaurants_json_csv(
    json_records: list[dict[str, Any]], csv_path: Path
) -> dict[str, Any]:
    """Compare restaurants.json and restaurants.csv record-by-record."""
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        csv_rows = list(csv.DictReader(f))

    mismatches: list[dict[str, Any]] = []
    json_by_id = {r["id"]: r for r in json_records}
    csv_by_id = {r["id"]: r for r in csv_rows}

    only_in_json = sorted(set(json_by_id) - set(csv_by_id))
    only_in_csv = sorted(set(csv_by_id) - set(json_by_id))

    for rid in sorted(set(json_by_id) & set(csv_by_id)):
        jr = json_by_id[rid]
        cr = csv_by_id[rid]
        diffs: dict[str, Any] = {}
        for field in ["name", "city", "cuisine", "description", "open_hours"]:
            if str(jr.get(field)) != cr.get(field):
                diffs[field] = {"json": jr.get(field), "csv": cr.get(field)}
        for float_field in ["lat", "lng", "rating"]:
            if float(jr.get(float_field)) != float(cr.get(float_field)):
                diffs[float_field] = {"json": jr.get(float_field), "csv": cr.get(float_field)}
        if int(jr.get("price_band")) != int(cr.get("price_band")):
            diffs["price_band"] = {"json": jr.get("price_band"), "csv": cr.get("price_band")}
        if jr.get("is_open") != _normalize_csv_bool(cr.get("is_open", "")):
            diffs["is_open"] = {"json": jr.get("is_open"), "csv": cr.get("is_open")}
        if diffs:
            mismatches.append({"id": rid, "diffs": diffs})

    return {
        "json_count": len(json_records),
        "csv_count": len(csv_rows),
        "only_in_json": only_in_json,
        "only_in_csv": only_in_csv,
        "field_mismatches_count": len(mismatches),
        "field_mismatches_sample": mismatches[:10],
    }


def compare_dishes_json_csv(
    json_records: list[dict[str, Any]], csv_path: Path
) -> dict[str, Any]:
    """Compare dishes.json and dishes.csv record-by-record."""
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        csv_rows = list(csv.DictReader(f))

    mismatches: list[dict[str, Any]] = []
    json_by_id = {d["id"]: d for d in json_records}
    csv_by_id = {d["id"]: d for d in csv_rows}

    only_in_json = sorted(set(json_by_id) - set(csv_by_id))
    only_in_csv = sorted(set(csv_by_id) - set(json_by_id))

    for did in sorted(set(json_by_id) & set(csv_by_id)):
        jd = json_by_id[did]
        cd = csv_by_id[did]
        diffs: dict[str, Any] = {}
        for field in ["restaurant_id", "name", "veg_type"]:
            if str(jd.get(field)) != cd.get(field):
                diffs[field] = {"json": jd.get(field), "csv": cd.get(field)}
        if jd.get("jain_friendly") != _normalize_csv_bool(cd.get("jain_friendly", "")):
            diffs["jain_friendly"] = {"json": jd.get("jain_friendly"), "csv": cd.get("jain_friendly")}
        for int_field in ["spice_level", "price", "prep_minutes"]:
            if int(jd.get(int_field)) != int(cd.get(int_field)):
                diffs[int_field] = {"json": jd.get(int_field), "csv": cd.get(int_field)}
        if float(jd.get("rating")) != float(cd.get("rating")):
            diffs["rating"] = {"json": jd.get("rating"), "csv": cd.get("rating")}
        csv_allergens = [a for a in cd.get("allergens", "").split(";") if a]
        if jd.get("allergens", []) != csv_allergens:
            diffs["allergens"] = {"json": jd.get("allergens"), "csv": csv_allergens}
        if diffs:
            mismatches.append({"id": did, "diffs": diffs})

    return {
        "json_count": len(json_records),
        "csv_count": len(csv_rows),
        "only_in_json": only_in_json,
        "only_in_csv": only_in_csv,
        "field_mismatches_count": len(mismatches),
        "field_mismatches_sample": mismatches[:10],
    }


def analyze_intents(
    intents: list[dict[str, Any]], restaurants: list[dict[str, Any]]
) -> dict[str, Any]:
    """Summarize all 40 sample intents while preserving original expected outcomes."""
    diet_dist: Counter[str] = Counter()
    city_dist: Counter[str] = Counter()
    profile_allergen_dist: Counter[str] = Counter()
    expect_key_dist: Counter[str] = Counter()
    restaurant_names = {str(r.get("name", "")).lower(): r.get("id") for r in restaurants}

    records: list[dict[str, Any]] = []
    for item in intents:
        profile = item.get("profile", {})
        expect = item.get("expect", {})
        text = str(item.get("text", ""))

        diet_dist[str(profile.get("diet"))] += 1
        city_dist[str(profile.get("city"))] += 1
        for a in profile.get("allergens", []):
            profile_allergen_dist[str(a)] += 1
        for k in expect.keys():
            expect_key_dist[k] += 1

        # Check if any restaurant name from the dataset appears in the request text
        matched_restaurants = [
            {"id": rid, "name": rname}
            for rname, rid in restaurant_names.items()
            if rname and rname in text.lower()
        ]

        records.append(
            {
                "id": item.get("id"),
                "text": text,
                "profile": profile,
                "expect": expect,
                "matched_dataset_restaurants": matched_restaurants,
            }
        )

    return {
        "record_count": len(intents),
        "profile_diet_distribution": dict(sorted(diet_dist.items())),
        "profile_city_distribution": dict(sorted(city_dist.items())),
        "profile_allergen_distribution": dict(sorted(profile_allergen_dist.items())),
        "expect_key_distribution": dict(sorted(expect_key_dist.items())),
        "intents": records,
    }


def run_inspection(extracted_dir: Path) -> dict[str, Any]:
    """Run full dataset inspection and return a structured report dictionary."""
    discovered = find_dataset_files(extracted_dir)
    if not discovered["restaurant_json"] or not discovered["dish_json"] or not discovered["intents_json"]:
        raise FileNotFoundError(f"Required dataset JSON files missing under {extracted_dir}")

    restaurants = json.loads(discovered["restaurant_json"].read_text(encoding="utf-8"))
    dishes = json.loads(discovered["dish_json"].read_text(encoding="utf-8"))
    intents = json.loads(discovered["intents_json"].read_text(encoding="utf-8"))

    restaurant_ids = {str(r["id"]) for r in restaurants if r.get("id")}

    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "extracted_dir": str(extracted_dir),
        "files_discovered": discovered["all_files"],
        "file_classification": {
            "restaurant_json": str(discovered["restaurant_json"].relative_to(extracted_dir).as_posix()),
            "restaurant_csv": str(discovered["restaurant_csv"].relative_to(extracted_dir).as_posix()) if discovered["restaurant_csv"] else None,
            "dish_json": str(discovered["dish_json"].relative_to(extracted_dir).as_posix()),
            "dish_csv": str(discovered["dish_csv"].relative_to(extracted_dir).as_posix()) if discovered["dish_csv"] else None,
            "intents_json": str(discovered["intents_json"].relative_to(extracted_dir).as_posix()),
            "readme": str(discovered["readme"].relative_to(extracted_dir).as_posix()) if discovered["readme"] else None,
        },
        "restaurants": analyze_restaurants(restaurants),
        "dishes": analyze_dishes(dishes, restaurant_ids),
        "json_csv_consistency": {
            "restaurants": compare_restaurants_json_csv(restaurants, discovered["restaurant_csv"])
            if discovered["restaurant_csv"]
            else None,
            "dishes": compare_dishes_json_csv(dishes, discovered["dish_csv"])
            if discovered["dish_csv"]
            else None,
        },
        "intents": analyze_intents(intents, restaurants),
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect Twiggy Genie v1 dataset.")
    parser.add_argument(
        "--extracted-dir",
        type=Path,
        default=Path("dataset/extracted"),
        help="Path to extracted dataset directory (default: dataset/extracted)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/dataset_inspection_report.json"),
        help="Path to write machine-readable JSON report (default: docs/dataset_inspection_report.json)",
    )
    parser.add_argument(
        "--stdout",
        action="store_true",
        help="Print full JSON report to stdout instead of only a summary.",
    )
    args = parser.parse_args()

    report = run_inspection(args.extracted_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.stdout:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        summary = {
            "report_written_to": str(args.output),
            "files_discovered": report["files_discovered"],
            "restaurant_count": report["restaurants"]["record_count"],
            "dish_count": report["dishes"]["record_count"],
            "intent_count": report["intents"]["record_count"],
            "prompt_injection_count": len(report["restaurants"]["prompt_injection_findings"]),
            "invalid_spice_levels_count": report["dishes"]["invalid_spice_levels_count"],
            "empty_allergen_list_count": report["dishes"]["allergen_summary"]["empty_list_count"],
            "empty_allergen_with_name_hint_count": report["dishes"]["allergen_summary"]["empty_allergen_with_name_hint_count"],
            "restaurant_json_csv_mismatches": report["json_csv_consistency"]["restaurants"]["field_mismatches_count"],
            "dish_json_csv_mismatches": report["json_csv_consistency"]["dishes"]["field_mismatches_count"],
        }
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
