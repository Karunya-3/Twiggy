"""Load the 40 sample evaluation intents without modifying original expected outcomes."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INTENTS_PATH = (
    REPO_ROOT / "dataset" / "extracted" / "twiggy_genie_v1" / "intents.json"
)


@dataclass(frozen=True)
class EvalScenario:
    id: int
    city: str
    diet: str
    allergens: list[str]
    budget: float | None
    text: str
    expect: dict[str, Any] = field(default_factory=dict)


def load_intents(
    intents_path: Path = DEFAULT_INTENTS_PATH, *, limit: int | None = None
) -> list[EvalScenario]:
    """Load sample intents from intents.json preserving original expect dicts verbatim."""
    raw_items = json.loads(intents_path.read_text(encoding="utf-8"))
    scenarios: list[EvalScenario] = []
    for item in raw_items:
        profile = item.get("profile", {})
        scenarios.append(
            EvalScenario(
                id=int(item["id"]),
                city=str(profile.get("city", "Bengaluru")),
                diet=str(profile.get("diet", "veg")),
                allergens=list(profile.get("allergens", [])),
                budget=float(profile["budget"]) if profile.get("budget") is not None else None,
                text=str(item["text"]),
                expect=dict(item.get("expect", {})),
            )
        )
    if limit is not None:
        return scenarios[:limit]
    return scenarios
