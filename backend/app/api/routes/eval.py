"""Evaluation token route for isolated automated testing."""

from fastapi import APIRouter, Depends

from app.api.deps import get_auth_service
from app.schemas.auth import EvalTokenRequest, EvalTokenResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post("/token", response_model=EvalTokenResponse)
async def issue_eval_token(
    payload: EvalTokenRequest,
    service: AuthService = Depends(get_auth_service),
) -> EvalTokenResponse:
    """Create a fresh isolated evaluation user and return a bearer token."""
    token = await service.create_eval_user_and_token(payload)
    return EvalTokenResponse(token=token)
