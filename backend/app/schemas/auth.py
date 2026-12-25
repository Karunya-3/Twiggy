"""Pydantic schemas for authentication, user profiles, and evaluation tokens."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

SupportedDiet = Literal["veg", "jain", "eggetarian", "nonveg"]

ALLERGEN_ALIASES: dict[str, str] = {
    "peanuts": "peanut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "eggs": "egg",
    "soya": "soy",
    "milk": "dairy",
    "wheat": "gluten",
}


def normalize_allergen_list(values: list[str]) -> list[str]:
    """Normalize allergen strings cleanly without dropping unknowns."""
    seen: list[str] = []
    for raw in values:
        cleaned = raw.strip().lower().replace(" ", "_")
        if not cleaned:
            continue
        canonical = ALLERGEN_ALIASES.get(cleaned, cleaned)
        if canonical not in seen:
            seen.append(canonical)
    return seen


def validate_password_strength(password: str) -> str:
    """Enforce baseline password strength (>=8 chars, upper, lower, digit)."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if not any(c.islower() for c in password):
        raise ValueError("Password must contain at least one lowercase letter")
    if not any(c.isupper() for c in password):
        raise ValueError("Password must contain at least one uppercase letter")
    if not any(c.isdigit() for c in password):
        raise ValueError("Password must contain at least one digit")
    return password


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    address: str = Field(default="", max_length=300)
    city: str = Field(..., min_length=1, max_length=80)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: SupportedDiet = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=20)
    default_budget: float | None = Field(default=None, ge=0, le=100000)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        return validate_password_strength(v)

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergen_list(v)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, min_length=1, max_length=80)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: SupportedDiet | None = None
    allergens: list[str] | None = Field(default=None, max_length=20)
    default_budget: float | None = Field(default=None, ge=0, le=100000)

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return normalize_allergen_list(v)


class UserProfileResponse(BaseModel):
    user_id: str
    name: str
    email: str
    address: str
    city: str
    lat: float | None = None
    lng: float | None = None
    diet: SupportedDiet
    allergens: list[str]
    default_budget: float | None = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserProfileResponse


class LogoutResponse(BaseModel):
    detail: str


class EvalTokenRequest(BaseModel):
    diet: SupportedDiet
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str = Field(..., min_length=1, max_length=80)
    budget: float | None = Field(default=None, ge=0, le=100000)

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergen_list(v)


class EvalTokenResponse(BaseModel):
    token: str
