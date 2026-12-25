"""Async MongoDB connection lifecycle using PyMongo's AsyncMongoClient."""

import logging
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class MongoManager:
    """Manages a single shared AsyncMongoClient and database handle."""

    client: AsyncMongoClient | None = None
    db: AsyncDatabase | None = None


_manager = MongoManager()


async def connect_to_mongo() -> AsyncDatabase:
    """Initialize AsyncMongoClient and verify connectivity with a ping."""
    settings = get_settings()
    if _manager.client is None:
        _manager.client = AsyncMongoClient(
            settings.MONGODB_URI,
            serverSelectionTimeoutMS=5000,
        )
        _manager.db = _manager.client[settings.DATABASE_NAME]

    await _manager.client.admin.command("ping")
    logger.info("Connected to MongoDB database '%s'", settings.DATABASE_NAME)
    return _manager.db


async def close_mongo_connection() -> None:
    """Close the AsyncMongoClient connection on application shutdown."""
    if _manager.client is not None:
        await _manager.client.close()
        _manager.client = None
        _manager.db = None
        logger.info("Closed MongoDB connection")


def get_database() -> AsyncDatabase:
    """Return the active AsyncDatabase instance."""
    if _manager.db is None:
        raise RuntimeError("Database connection has not been initialized.")
    return _manager.db


async def ping_database() -> bool:
    """Return True if MongoDB responds to ping, False otherwise."""
    if _manager.client is None:
        return False
    try:
        await _manager.client.admin.command("ping")
        return True
    except PyMongoError as exc:
        logger.warning("MongoDB ping failed: %s", exc)
        return False
