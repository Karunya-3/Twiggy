"""MongoDB collection name definitions for Twiggy Genie."""

from pymongo.asynchronous.database import AsyncDatabase

USERS_COLLECTION = "users"
RESTAURANTS_COLLECTION = "restaurants"
DISHES_COLLECTION = "dishes"
CARTS_COLLECTION = "carts"
ORDERS_COLLECTION = "orders"
CONFIRMATIONS_COLLECTION = "confirmations"
CONVERSATIONS_COLLECTION = "conversations"
ORDER_EVENTS_COLLECTION = "order_events"
INTENTS_COLLECTION = "intents"
REVOKED_TOKENS_COLLECTION = "revoked_tokens"

ALL_COLLECTIONS = (
    USERS_COLLECTION,
    RESTAURANTS_COLLECTION,
    DISHES_COLLECTION,
    CARTS_COLLECTION,
    ORDERS_COLLECTION,
    CONFIRMATIONS_COLLECTION,
    CONVERSATIONS_COLLECTION,
    ORDER_EVENTS_COLLECTION,
    INTENTS_COLLECTION,
    REVOKED_TOKENS_COLLECTION,
)


async def ensure_collections(db: AsyncDatabase) -> None:
    """Create any missing collections explicitly so all 8 collections exist on startup."""
    existing = set(await db.list_collection_names())
    for name in ALL_COLLECTIONS:
        if name not in existing:
            await db.create_collection(name)
