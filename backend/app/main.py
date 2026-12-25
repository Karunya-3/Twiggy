"""FastAPI application entrypoint for Twiggy Genie."""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.core.middleware import RateLimitMiddleware, RequestSizeLimitMiddleware
from app.database.collections import ensure_collections
from app.database.connection import close_mongo_connection, connect_to_mongo
from app.database.indexes import ensure_indexes

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Manage MongoDB connection, collections, and indexes across app lifecycle."""
    settings = get_settings()
    setup_logging(settings.ENVIRONMENT)
    logger.info("Starting Twiggy Genie API in '%s' mode", settings.ENVIRONMENT)

    db = await connect_to_mongo()
    await ensure_collections(db)
    await ensure_indexes(db)

    try:
        yield
    finally:
        await close_mongo_connection()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="Twiggy Genie API",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_body_bytes=settings.MAX_REQUEST_BODY_BYTES,
    )
    app.add_middleware(
        RateLimitMiddleware,
        max_requests=settings.RATE_LIMIT_REQUESTS,
        window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
    )

    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
