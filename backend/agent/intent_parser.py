"""Deterministic natural-language intent & constraint parser for Genie."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.schemas.auth import normalize_allergen_list

DIET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("jain", re.compile(r"\b(jain|bina pyaaz|bina lahsun)\b", re.IGNORECASE)),
    ("eggetarian", re.compile(r"\b(eggetarian|anda)\b", re.IGNORECASE)),
    ("veg", re.compile(r"\b(veg|vegetarian|shakahari)\b", re.IGNORECASE)),
    ("nonveg", re.compile(r"\b(non-?veg|non vegetarian|chicken|mutton|fish|prawn|murgh|gosht)\b", re.IGNORECASE)),
)

CUISINES = (
    "south indian",
    "north indian",
    "biryani",
    "chinese",
    "street food",
    "desserts",
    "healthy",
    "seafood",
)

ALLERGEN_MENTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "peanut": re.compile(r"\b(no peanuts?|allergic to peanuts?|peanut[- ]free)\b", re.IGNORECASE),
    "dairy": re.compile(r"\b(no dairy|without dairy|allergic to dairy|dairy[- ]free)\b", re.IGNORECASE),
    "gluten": re.compile(r"\b(no gluten|gluten[- ]free|allergic to gluten)\b", re.IGNORECASE),
    "soy": re.compile(r"\b(no soy|allergic to soy|soy[- ]free)\b", re.IGNORECASE),
    "shellfish": re.compile(r"\b(no shellfish|allergic to shellfish|shellfish[- ]free)\b", re.IGNORECASE),
    "egg": re.compile(r"\b(no eggs?|allergic to eggs?|egg[- ]free)\b", re.IGNORECASE),
    "tree_nut": re.compile(r"\b(no tree nuts?|allergic to tree nuts?|nut[- ]free)\b", re.IGNORECASE),
}

EXPLICIT_APPROVAL_RE = re.compile(
    r"\b(yes[, ]*(please )?(place|confirm|submit|proceed|book)|confirm( the)? order|place( the)? order|go ahead and (place|order)|approve|haan[, ]*(order|confirm) kar do|order kar do|confirm kar do)\b",
    re.IGNORECASE,
)

VAGUE_APPROVAL_RE = re.compile(
    r"^\s*(looks good|sounds good|nice|cool|ok|okay|great|fine)\s*[!.]*\s*$",
    re.IGNORECASE,
)


@dataclass
class ParsedIntent:
    intent: str
    explicit_diet: str | None = None
    explicit_allergens: list[str] = field(default_factory=list)
    cuisine: str | None = None
    spice_preference: int | None = None
    budget: float | None = None
    max_eta_minutes: int | None = None
    quantity: int | None = None
    restaurant_preference: str | None = None
    address_preference: str | None = None
    effective_diet: str = "veg"
    effective_allergens: list[str] = field(default_factory=list)
    effective_budget: float | None = None
    missing_information: list[str] = field(default_factory=list)
    clarification_question: str | None = None
    is_explicit_approval: bool = False
    is_vague_approval: bool = False


def parse_user_intent(
    text: str,
    *,
    user_profile: dict[str, Any],
    context: dict[str, Any] | None = None,
) -> ParsedIntent:
    """Extract structured intent, explicit vs profile constraints, and ambiguity."""
    ctx = context or {}
    lowered = text.strip().lower()

    # Extract explicit diet
    explicit_diet: str | None = None
    for diet_name, pat in DIET_PATTERNS:
        if pat.search(text):
            explicit_diet = diet_name
            break

    # Extract explicit allergens
    explicit_allergens: list[str] = []
    for allergen_name, pat in ALLERGEN_MENTION_PATTERNS.items():
        if pat.search(text):
            explicit_allergens.append(allergen_name)

    # Extract cuisine
    cuisine: str | None = None
    for c in CUISINES:
        if c in lowered:
            cuisine = c.title()
            break

    # Extract spice preference (English + Hinglish)
    spice_pref: int | None = None
    if re.search(r"\b(very spicy|extra spicy|super spicy|bahut teekha|jyada teekha)\b", lowered):
        spice_pref = 5
    elif re.search(r"\b(spicy|teekha|mirchi|masaledar|chatpata)\b", lowered):
        spice_pref = 4
    elif re.search(r"\b(mild|less spicy|not spicy|light|kam teekha|halka)\b", lowered):
        spice_pref = 2

    # Extract budget ("under 300", "300 ke andar", "300 tak")
    budget: float | None = None
    budget_match = re.search(
        r"(?:\b(?:under|below|within|max|budget)\s*(?:rs\.?|inr|rupees)?\s*(\d+(?:\.\d+)?)\b|\b(\d+(?:\.\d+)?)\s*(?:ke andar|tak|rupaye)\b)",
        lowered,
    )
    if budget_match:
        budget = float(budget_match.group(1) or budget_match.group(2))

    # Extract ETA ("in 30 minutes", "30 minute mein")
    max_eta: int | None = None
    eta_match = re.search(
        r"(?:\b(?:in|within|under)\s*)?\b(\d+)\s*(?:min|mins|minute|minutes)(?:\s*mein)?\b",
        lowered,
    )
    if eta_match:
        max_eta = int(eta_match.group(1))

    # Extract quantity
    quantity: int | None = None
    qty_match = re.search(r"\b(\d+)\s+(?:of|paneer|biryani|dosa|idli|items?)\b", lowered)
    if qty_match:
        quantity = int(qty_match.group(1))
    elif any(p in lowered for p in ("make it two", "for two", "do kar do")):
        quantity = 2

    # Address preference
    address_pref: str | None = None
    if "default address" in lowered:
        address_pref = str(user_profile.get("address") or user_profile.get("city") or "")

    # Saved profile safety precedence
    profile_diet = str(user_profile.get("diet", "veg"))
    # Stricter profile diet cannot be relaxed by conversational text
    effective_diet = profile_diet
    profile_allergens = normalize_allergen_list(list(user_profile.get("allergens", [])))
    effective_allergens = normalize_allergen_list(profile_allergens + explicit_allergens)
    effective_budget = budget if budget is not None else user_profile.get("default_budget")

    is_explicit_approval = bool(EXPLICIT_APPROVAL_RE.search(text))
    is_vague_approval = bool(VAGUE_APPROVAL_RE.match(text))

    # Determine intent & ambiguity
    intent = "order"
    clarification: str | None = None
    missing: list[str] = []

    if re.search(r"\btrack\b", lowered):
        intent = "track"
    elif re.search(r"\bcancel\b", lowered):
        intent = "cancel"
    elif re.search(r"\b(last time|previous order|last order)\b", lowered):
        intent = "reorder_last"
    elif is_explicit_approval and ctx.get("active_confirmation_id"):
        intent = "confirm_order"
    elif is_vague_approval and ctx.get("active_confirmation_id"):
        intent = "clarify_needed"
        clarification = (
            "Please confirm explicitly if you would like me to place this order "
            "(for example: 'Yes, place the order')."
        )
    elif re.search(r"\bsecond restaurant\b", lowered):
        restaurants = ctx.get("last_restaurants") or []
        if len(restaurants) < 2:
            intent = "clarify_needed"
            missing.append("restaurant_reference")
            clarification = (
                "I don't have a second restaurant from our recent search. "
                "Which restaurant would you like to order from?"
            )
    elif lowered in {"make it two", "remove that", "something nice", "something good", "order something good"}:
        if lowered in {"make it two", "remove that"} and not (ctx.get("last_cart_items") or ctx.get("last_dishes")):
            intent = "clarify_needed"
            missing.append("target_dish")
            clarification = "Which dish in your cart or recent options are you referring to?"
        elif lowered in {"something nice", "something good", "order something good"}:
            intent = "clarify_needed"
            missing.append("meal_preference")
            if not user_profile.get("diet"):
                clarification = "Would you prefer vegetarian or non-vegetarian food?"
            else:
                clarification = (
                    f"What kind of {effective_diet} dish or cuisine are you in the mood for today?"
                )

    return ParsedIntent(
        intent=intent,
        explicit_diet=explicit_diet,
        explicit_allergens=explicit_allergens,
        cuisine=cuisine,
        spice_preference=spice_pref,
        budget=budget,
        max_eta_minutes=max_eta,
        quantity=quantity,
        address_preference=address_pref,
        effective_diet=effective_diet,
        effective_allergens=effective_allergens,
        effective_budget=effective_budget,
        missing_information=missing,
        clarification_question=clarification,
        is_explicit_approval=is_explicit_approval,
        is_vague_approval=is_vague_approval,
    )
