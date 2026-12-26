"""Time-of-day and weather-aware food suggestion routes."""

from fastapi import APIRouter, Depends, Query
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import get_current_user, get_db
from app.repositories.restaurant_repo import RestaurantRepository
from app.services.suggestion_service import SuggestionService

router = APIRouter(prefix="/api", tags=["suggestions"])


@router.get("/suggestions")
async def get_suggestions(
    limit: int = Query(default=6, ge=1, le=12),
    user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    return await SuggestionService(RestaurantRepository(db)).get_contextual_suggestions(
        user, limit=limit
    )
