"""FastAPI dependencies for authentication and service wiring."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.asynchronous.database import AsyncDatabase

from app.core.security import decode_access_token
from app.database.connection import get_database
from app.repositories.cart_repo import CartRepository
from app.repositories.confirmation_repo import ConfirmationRepository
from app.repositories.order_repo import OrderRepository
from app.repositories.preference_repo import PreferenceRepository
from app.repositories.restaurant_repo import RestaurantRepository
from app.repositories.token_repo import TokenRepository
from app.repositories.user_repo import UserRepository
from app.services.auth_service import AuthService
from app.services.cart_service import CartService
from app.services.confirmation_service import ConfirmationService
from app.services.order_service import OrderService
from app.services.preference_service import PreferenceService
from app.services.restaurant_service import RestaurantService

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthenticatedContext:
    user: dict[str, Any]
    jti: str
    exp: int
    token: str = ""


def get_db() -> AsyncDatabase:
    return get_database()


async def get_auth_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncDatabase = Depends(get_db),
) -> AuthenticatedContext:
    """Validate Bearer JWT (header or HttpOnly cookie), check revocation, and load user."""
    raw_token: str | None = None
    if credentials is not None and credentials.scheme.lower() == "bearer":
        raw_token = credentials.credentials
    elif request.cookies.get("twiggy_access_token"):
        raw_token = request.cookies.get("twiggy_access_token")

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authentication credentials.",
        )

    try:
        payload = decode_access_token(raw_token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
        ) from exc

    jti = str(payload["jti"])
    user_id = str(payload["sub"])
    exp = int(payload["exp"])

    if await TokenRepository(db).is_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked.",
        )

    user = await UserRepository(db).get_by_user_id(user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists.",
        )
    return AuthenticatedContext(
        user=user,
        jti=jti,
        exp=exp,
        token=raw_token,
    )


async def get_current_user(
    ctx: AuthenticatedContext = Depends(get_auth_context),
) -> dict[str, Any]:
    return ctx.user


async def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncDatabase = Depends(get_db),
) -> dict[str, Any] | None:
    """Return authenticated user if Bearer token or cookie is provided, else None."""
    if credentials is None and not request.cookies.get("twiggy_access_token"):
        return None
    ctx = await get_auth_context(request=request, credentials=credentials, db=db)
    return ctx.user


def get_auth_service(db: AsyncDatabase = Depends(get_db)) -> AuthService:
    return AuthService(UserRepository(db), TokenRepository(db))


def get_restaurant_service(db: AsyncDatabase = Depends(get_db)) -> RestaurantService:
    return RestaurantService(RestaurantRepository(db))


def get_cart_service(db: AsyncDatabase = Depends(get_db)) -> CartService:
    return CartService(
        CartRepository(db),
        RestaurantRepository(db),
        ConfirmationRepository(db),
    )


def get_confirmation_service(db: AsyncDatabase = Depends(get_db)) -> ConfirmationService:
    return ConfirmationService(
        ConfirmationRepository(db),
        CartRepository(db),
        RestaurantRepository(db),
    )


def get_order_service(db: AsyncDatabase = Depends(get_db)) -> OrderService:
    cart_repo = CartRepository(db)
    rest_repo = RestaurantRepository(db)
    conf_service = ConfirmationService(ConfirmationRepository(db), cart_repo, rest_repo)
    return OrderService(OrderRepository(db), cart_repo, rest_repo, conf_service)


def get_preference_service(db: AsyncDatabase = Depends(get_db)) -> PreferenceService:
    return PreferenceService(PreferenceRepository(db), RestaurantRepository(db))
