"""MongoDB index definitions and idempotent index creation."""

import logging
from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from app.database.collections import (
    CARTS_COLLECTION,
    CONFIRMATIONS_COLLECTION,
    CONVERSATIONS_COLLECTION,
    DISHES_COLLECTION,
    GROUP_ORDERS_COLLECTION,
    INTENTS_COLLECTION,
    ORDER_EVENTS_COLLECTION,
    ORDERS_COLLECTION,
    RESTAURANTS_COLLECTION,
    REVOKED_TOKENS_COLLECTION,
    USER_PREFERENCES_COLLECTION,
    USERS_COLLECTION,
)

logger = logging.getLogger(__name__)


def get_index_specs() -> dict[str, list[IndexModel]]:
    """Return all required MongoDB IndexModels grouped by collection name."""
    return {
        USERS_COLLECTION: [
            IndexModel([("email", ASCENDING)], unique=True, name="uniq_users_email"),
            IndexModel([("user_id", ASCENDING)], unique=True, name="uniq_users_user_id"),
        ],
        RESTAURANTS_COLLECTION: [
            IndexModel([("id", ASCENDING)], unique=True, name="uniq_restaurants_id"),
            IndexModel([("city", ASCENDING)], name="idx_restaurants_city"),
            IndexModel([("cuisine", ASCENDING)], name="idx_restaurants_cuisine"),
            IndexModel([("rating", DESCENDING)], name="idx_restaurants_rating"),
            IndexModel([("is_open", ASCENDING)], name="idx_restaurants_is_open"),
            IndexModel(
                [("city", ASCENDING), ("is_open", ASCENDING), ("cuisine", ASCENDING)],
                name="idx_restaurants_city_open_cuisine",
            ),
        ],
        DISHES_COLLECTION: [
            IndexModel([("id", ASCENDING)], unique=True, name="uniq_dishes_id"),
            IndexModel([("restaurant_id", ASCENDING)], name="idx_dishes_restaurant_id"),
            IndexModel([("veg_type", ASCENDING)], name="idx_dishes_veg_type"),
            IndexModel([("jain_friendly", ASCENDING)], name="idx_dishes_jain_friendly"),
            IndexModel([("price", ASCENDING)], name="idx_dishes_price"),
            IndexModel([("rating", DESCENDING)], name="idx_dishes_rating"),
            IndexModel(
                [("veg_type", ASCENDING), ("jain_friendly", ASCENDING), ("price", ASCENDING)],
                name="idx_dishes_diet_price",
            ),
        ],
        CARTS_COLLECTION: [
            IndexModel([("user_id", ASCENDING)], unique=True, name="uniq_carts_user_id"),
        ],
        ORDERS_COLLECTION: [
            IndexModel([("order_id", ASCENDING)], unique=True, name="uniq_orders_order_id"),
            IndexModel([("user_id", ASCENDING)], name="idx_orders_user_id"),
            IndexModel([("created_at", DESCENDING)], name="idx_orders_created_at"),
            IndexModel(
                [("user_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_orders_user_created_at",
            ),
        ],
        CONFIRMATIONS_COLLECTION: [
            IndexModel(
                [("confirmation_id", ASCENDING)],
                unique=True,
                name="uniq_confirmations_id",
            ),
            IndexModel(
                [("expires_at", ASCENDING)],
                expireAfterSeconds=0,
                name="ttl_confirmations_expires_at",
            ),
        ],
        CONVERSATIONS_COLLECTION: [
            IndexModel(
                [("user_id", ASCENDING), ("updated_at", DESCENDING)],
                name="idx_conversations_user_updated",
            ),
        ],
        ORDER_EVENTS_COLLECTION: [
            IndexModel(
                [("order_id", ASCENDING), ("created_at", ASCENDING)],
                name="idx_order_events_order_created",
            ),
        ],
        INTENTS_COLLECTION: [
            IndexModel([("id", ASCENDING)], unique=True, name="uniq_intents_id"),
        ],
        REVOKED_TOKENS_COLLECTION: [
            IndexModel([("jti", ASCENDING)], unique=True, name="uniq_revoked_jti"),
            IndexModel(
                [("expires_at", ASCENDING)],
                expireAfterSeconds=0,
                name="ttl_revoked_tokens_expires_at",
            ),
        ],
        USER_PREFERENCES_COLLECTION: [
            IndexModel(
                [("user_id", ASCENDING)],
                unique=True,
                name="uniq_user_preferences_user_id",
            ),
        ],
        GROUP_ORDERS_COLLECTION: [
            IndexModel([("group_id", ASCENDING)], unique=True, name="uniq_group_orders_id"),
            IndexModel([("share_token", ASCENDING)], unique=True, name="uniq_group_orders_share_token"),
        ],
    }


async def ensure_indexes(db: AsyncDatabase) -> None:
    """Create all configured indexes idempotently across collections."""
    for collection_name, indexes in get_index_specs().items():
        await db[collection_name].create_indexes(indexes)
    logger.info("Ensured MongoDB indexes across %d collections", len(get_index_specs()))
