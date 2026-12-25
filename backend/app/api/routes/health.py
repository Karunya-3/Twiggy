"""Health check route verifying API and MongoDB connectivity."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.database.connection import ping_database
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse | JSONResponse:
    """Verify API responsiveness and MongoDB connectivity without leaking secrets."""
    settings = get_settings()
    db_ok = await ping_database()
    payload = HealthResponse(
        status="ok" if db_ok else "degraded",
        database="connected" if db_ok else "disconnected",
        environment=settings.ENVIRONMENT,
    )
    if not db_ok:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )
    return payload
