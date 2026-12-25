"""Authentication, user profile, and isolated evaluation-token service."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import status
from pymongo.errors import DuplicateKeyError

from app.core.audit import log_audit_event
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    generate_secure_id,
    hash_password,
    verify_password,
)
from app.repositories.token_repo import TokenRepository
from app.repositories.user_repo import UserRepository
from app.schemas.auth import (
    EvalTokenRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileResponse,
)
from app.services.eta_service import resolve_city_coordinates


def to_user_profile_response(user: dict[str, Any]) -> UserProfileResponse:
    """Map database user document to public profile schema (never exposing password_hash)."""
    return UserProfileResponse(
        user_id=user["user_id"],
        name=user["name"],
        email=user["email"],
        address=user.get("address", ""),
        city=user["city"],
        lat=user.get("lat"),
        lng=user.get("lng"),
        diet=user["diet"],
        allergens=list(user.get("allergens", [])),
        default_budget=user.get("default_budget"),
        created_at=user["created_at"],
    )


class AuthService:
    def __init__(self, user_repo: UserRepository, token_repo: TokenRepository) -> None:
        self.user_repo = user_repo
        self.token_repo = token_repo

    async def register(self, payload: RegisterRequest) -> TokenResponse:
        email = payload.email.strip().lower()
        existing = await self.user_repo.get_by_email(email)
        if existing is not None:
            log_audit_event("auth.register", outcome="conflict", details={"email": email})
            raise AppError("An account with this email already exists.", status.HTTP_409_CONFLICT)

        now = datetime.now(timezone.utc)
        user_id = generate_secure_id("usr_")
        city = payload.city.strip()
        lat, lng = payload.lat, payload.lng
        if lat is None or lng is None:
            lat, lng = resolve_city_coordinates(city)

        doc: dict[str, Any] = {
            "user_id": user_id,
            "name": payload.name.strip(),
            "email": email,
            "password_hash": hash_password(payload.password),
            "address": payload.address.strip(),
            "city": city,
            "lat": lat,
            "lng": lng,
            "diet": payload.diet,
            "allergens": payload.allergens,
            "default_budget": payload.default_budget,
            "is_eval": False,
            "created_at": now,
        }
        try:
            await self.user_repo.create_user(doc)
        except DuplicateKeyError as exc:
            raise AppError("An account with this email already exists.", status.HTTP_409_CONFLICT) from exc

        token, _jti, expires_at = create_access_token(user_id)
        log_audit_event("auth.register", user_id=user_id, outcome="success")
        return TokenResponse(
            access_token=token,
            expires_at=expires_at,
            user=to_user_profile_response(doc),
        )

    async def login(self, payload: LoginRequest) -> TokenResponse:
        email = payload.email.strip().lower()
        user = await self.user_repo.get_by_email(email)
        if user is None or not verify_password(payload.password, user.get("password_hash", "")):
            log_audit_event("auth.login", outcome="failure", details={"email": email})
            raise AppError("Invalid email or password.", status.HTTP_401_UNAUTHORIZED)

        token, _jti, expires_at = create_access_token(user["user_id"], is_eval=bool(user.get("is_eval", False)))
        log_audit_event("auth.login", user_id=user["user_id"], outcome="success")
        return TokenResponse(
            access_token=token,
            expires_at=expires_at,
            user=to_user_profile_response(user),
        )

    async def logout(self, jti: str, user_id: str, exp_ts: int) -> None:
        expires_at = datetime.fromtimestamp(exp_ts, tz=timezone.utc)
        await self.token_repo.revoke(jti, user_id, expires_at)
        log_audit_event("auth.logout", user_id=user_id, outcome="success")

    async def update_profile(
        self, user_id: str, payload: ProfileUpdateRequest
    ) -> UserProfileResponse:
        updates = payload.model_dump(exclude_none=True)
        if "name" in updates:
            updates["name"] = updates["name"].strip()
        if "address" in updates:
            updates["address"] = updates["address"].strip()
        if "city" in updates:
            updates["city"] = updates["city"].strip()
            if "lat" not in updates and "lng" not in updates:
                c_lat, c_lng = resolve_city_coordinates(updates["city"])
                if c_lat is not None and c_lng is not None:
                    updates["lat"] = c_lat
                    updates["lng"] = c_lng

        updated = await self.user_repo.update_profile(user_id, updates)
        if updated is None:
            raise AppError("User not found.", status.HTTP_404_NOT_FOUND)
        log_audit_event("auth.profile_update", user_id=user_id, outcome="success")
        return to_user_profile_response(updated)

    async def create_eval_user_and_token(self, payload: EvalTokenRequest) -> str:
        """Create a fresh isolated evaluation user and return a signed bearer token."""
        settings = get_settings()
        if not settings.is_eval_enabled:
            raise AppError("Evaluation endpoint is disabled.", status.HTTP_403_FORBIDDEN)

        now = datetime.now(timezone.utc)
        user_id = generate_secure_id("eval_", nbytes=16)
        random_secret = generate_secure_id("pw_", nbytes=24)
        city = payload.city.strip()
        lat, lng = resolve_city_coordinates(city)
        doc: dict[str, Any] = {
            "user_id": user_id,
            "name": f"Eval User {user_id[:12]}",
            "email": f"{user_id}@eval.twiggy.local",
            "password_hash": hash_password(random_secret),
            "address": f"Evaluation Address, {city}",
            "city": city,
            "lat": lat,
            "lng": lng,
            "diet": payload.diet,
            "allergens": payload.allergens,
            "default_budget": payload.budget,
            "is_eval": True,
            "created_at": now,
        }
        await self.user_repo.create_user(doc)
        token, _jti, _expires_at = create_access_token(user_id, is_eval=True)
        log_audit_event("eval.token_created", user_id=user_id, outcome="success")
        return token
