"""Idempotent MongoDB dataset importer for Twiggy Genie.

Run from backend/:
    python -m app.data.import_dataset
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pymongo import UpdateOne
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.data.normalize_dataset import normalize_dataset
from app.data.validate_dataset import load_authoritative_sources, validate_dataset
from app.database.collections import (
    DISHES_COLLECTION,
    INTENTS_COLLECTION,
    RESTAURANTS_COLLECTION,
    ensure_collections,
)
from app.database.connection import close_mongo_connection, connect_to_mongo
from app.database.indexes import ensure_indexes

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_EXTRACTED_DIR = REPO_ROOT / "dataset" / "extracted"
DEFAULT_REPORT_PATH = REPO_ROOT / "docs" / "IMPORT_REPORT.md"


async def bulk_upsert_by_id(
    db: AsyncDatabase,
    collection_name: str,
    records: list[dict[str, Any]],
) -> dict[str, int]:
    """Perform idempotent bulk upserts keyed on the stable source 'id' field."""
    if not records:
        return {"matched": 0, "modified": 0, "upserted": 0, "total_in_db": 0}

    operations = [
        UpdateOne({"id": rec["id"]}, {"$set": rec}, upsert=True) for rec in records
    ]
    result = await db[collection_name].bulk_write(operations, ordered=False)
    total_in_db = await db[collection_name].count_documents({})
    return {
        "matched": result.matched_count,
        "modified": result.modified_count,
        "upserted": result.upserted_count,
        "total_in_db": total_in_db,
    }


def render_import_report(summary: dict[str, Any]) -> str:
    """Render docs/IMPORT_REPORT.md strictly from observed execution summary."""
    validation = summary["validation"]
    db_status = summary["database_status"]
    db_counts = summary.get("db_counts") or {}
    bulk = summary.get("bulk_results") or {}
    allergen_q = validation["allergen_metadata_quality"]

    lines = [
        "# Twiggy Genie — Dataset Import Report",
        "",
        f"- **Generated At (UTC):** `{summary['generated_at']}`",
        f"- **Database Status:** `{db_status}`",
        f"- **Execution Time:** `{summary['execution_seconds']:.3f}s`",
        "",
        "## 1. Execution Command",
        "",
        "```powershell",
        "cd backend",
        "python -m app.data.import_dataset",
        "```",
        "",
        "## 2. Record Counts",
        "",
        "| Collection | Validated Source Count | Actual MongoDB Count | Upserted | Matched |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]

    for col in ("restaurants", "dishes", "intents"):
        src_cnt = validation["counts"][col]
        db_cnt = db_counts.get(col, "N/A (not connected)")
        upserted = bulk.get(col, {}).get("upserted", "N/A")
        matched = bulk.get(col, {}).get("matched", "N/A")
        lines.append(f"| `{col}` | {src_cnt} | {db_cnt} | {upserted} | {matched} |")

    lines.extend(
        [
            "",
            "## 3. Data Integrity & Quality Summary",
            "",
            f"- **Validation Passed (`is_valid`):** `{validation['is_valid']}`",
            f"- **Invalid Records (blocking errors):** `{len(validation['errors'])}`",
            f"- **Duplicate Restaurant IDs:** `{len(validation['duplicates']['restaurants'])}`",
            f"- **Duplicate Dish IDs:** `{len(validation['duplicates']['dishes'])}`",
            f"- **Duplicate Intent IDs:** `{len(validation['duplicates']['intents'])}`",
            f"- **Missing Fields (restaurants / dishes):** `{validation['missing_fields']['restaurants']}` / `{validation['missing_fields']['dishes']}`",
            f"- **Unresolved Restaurant References:** `{validation['unresolved_restaurant_references']}`",
            "",
            "### Allergen Metadata Quality",
            "",
            f"- **Known Allergens (`allergen_status = 'known_allergens'`):** `{allergen_q['known_allergens']}`",
            f"- **Unknown / Empty Allergen List (`allergen_status = 'unknown'`):** `{allergen_q['unknown_or_empty']}` (preserved as unknown; never assumed safe)",
            "",
            "### Validation Warnings",
            "",
        ]
    )

    if validation["warnings"]:
        for w in validation["warnings"]:
            lines.append(f"- **{w['type']}**: count = `{w.get('count', 'N/A')}`")
    else:
        lines.append("- None")

    if summary.get("database_error"):
        lines.extend(
            [
                "",
                "## 4. Database Connection Notice",
                "",
                f"> MongoDB import did not complete: `{summary['database_error']}`",
            ]
        )

    lines.append("")
    return "\n".join(lines)


async def run_import(
    extracted_dir: Path = DEFAULT_EXTRACTED_DIR,
    report_path: Path = DEFAULT_REPORT_PATH,
) -> dict[str, Any]:
    """Validate, normalize, and idempotently import dataset into MongoDB."""
    start = time.perf_counter()
    sources = load_authoritative_sources(extracted_dir)
    validation = validate_dataset(
        restaurants=sources["restaurants"],
        dishes=sources["dishes"],
        intents=sources["intents"],
        json_csv_comparison=sources["json_csv_comparison"],
    )
    if not validation["is_valid"]:
        raise ValueError(f"Dataset validation failed: {validation['errors']}")

    normalized = normalize_dataset(
        restaurants=sources["restaurants"],
        dishes=sources["dishes"],
        intents=sources["intents"],
    )

    summary: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "extracted_dir": str(extracted_dir),
        "validation": validation,
        "database_status": "pending",
        "bulk_results": {},
        "db_counts": {},
        "database_error": None,
        "execution_seconds": 0.0,
    }

    try:
        db = await connect_to_mongo()
        await ensure_collections(db)
        await ensure_indexes(db)

        rest_res = await bulk_upsert_by_id(
            db, RESTAURANTS_COLLECTION, normalized["restaurants"]
        )
        dish_res = await bulk_upsert_by_id(db, DISHES_COLLECTION, normalized["dishes"])
        intent_res = await bulk_upsert_by_id(
            db, INTENTS_COLLECTION, normalized["intents"]
        )

        summary["database_status"] = "connected"
        summary["bulk_results"] = {
            "restaurants": rest_res,
            "dishes": dish_res,
            "intents": intent_res,
        }
        summary["db_counts"] = {
            "restaurants": rest_res["total_in_db"],
            "dishes": dish_res["total_in_db"],
            "intents": intent_res["total_in_db"],
        }
    except PyMongoError as exc:
        summary["database_status"] = "unavailable"
        summary["database_error"] = str(exc)
    finally:
        await close_mongo_connection()

    summary["execution_seconds"] = round(time.perf_counter() - start, 4)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_import_report(summary), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Twiggy Genie dataset into MongoDB.")
    parser.add_argument(
        "--extracted-dir",
        type=Path,
        default=DEFAULT_EXTRACTED_DIR,
        help="Path to extracted dataset directory",
    )
    parser.add_argument(
        "--report-path",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="Path to write docs/IMPORT_REPORT.md",
    )
    args = parser.parse_args()

    summary = asyncio.run(run_import(args.extracted_dir, args.report_path))
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if summary["database_status"] != "connected":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
