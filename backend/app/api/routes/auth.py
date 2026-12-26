"""Authentication and user profile routes."""

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import (
    AuthenticatedContext,
    get_auth_context,
    get_auth_service,
    get_current_user,
    get_preference_service,
)
from app.services.preference_service import PreferenceService
from app.core.config import get_settings
from app.schemas.auth import (
    LoginRequest,
    LogoutResponse,
    ProfileUpdateRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileResponse,
)
from app.services.auth_service import AuthService, to_user_profile_response

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_auth_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    is_prod = settings.ENVIRONMENT.lower() == "production"
    response.set_cookie(
        key="twiggy_access_token",
        value=token,
        httponly=True,
        secure=is_prod,
        samesite="none" if is_prod else "lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    token_resp = await service.register(payload)
    _set_auth_cookie(response, token_resp.access_token)
    return token_resp


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    token_resp = await service.login(payload)
    _set_auth_cookie(response, token_resp.access_token)
    return token_resp


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    response: Response,
    ctx: AuthenticatedContext = Depends(get_auth_context),
    service: AuthService = Depends(get_auth_service),
) -> LogoutResponse:
    await service.logout(ctx.jti, ctx.user["user_id"], ctx.exp)
    is_prod = get_settings().ENVIRONMENT.lower() == "production"
    response.delete_cookie(
        key="twiggy_access_token",
        path="/",
        secure=is_prod,
        samesite="none" if is_prod else "lax",
    )
    return LogoutResponse(detail="Successfully logged out.")


@router.get("/me", response_model=UserProfileResponse)
async def get_me(
    user: dict = Depends(get_current_user),
) -> UserProfileResponse:
    return to_user_profile_response(user)


@router.patch("/me", response_model=UserProfileResponse)
@router.put("/me", response_model=UserProfileResponse)
async def update_me(
    payload: ProfileUpdateRequest,
    user: dict = Depends(get_current_user),
    service: AuthService = Depends(get_auth_service),
) -> UserProfileResponse:
    return await service.update_profile(user["user_id"], payload)


@router.get("/me/preferences")
async def get_my_preferences(
    user: dict = Depends(get_current_user),
    pref_service: PreferenceService = Depends(get_preference_service),
) -> dict:
    """Return learned preferences derived strictly from completed DELIVERED orders."""
    return await pref_service.get_preferences(user["user_id"])
