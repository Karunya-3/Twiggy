"""API route modules."""

from fastapi import APIRouter

from app.api.routes.agent import router as agent_router
from app.api.routes.auth import router as auth_router
from app.api.routes.cart import router as cart_router
from app.api.routes.eval import router as eval_router
from app.api.routes.group_orders import router as group_orders_router
from app.api.routes.health import router as health_router
from app.api.routes.orders import router as orders_router
from app.api.routes.restaurants import router as restaurants_router
from app.api.routes.suggestions import router as suggestions_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(eval_router)
api_router.include_router(restaurants_router)
api_router.include_router(cart_router)
api_router.include_router(orders_router)
api_router.include_router(agent_router)
api_router.include_router(group_orders_router)
api_router.include_router(suggestions_router)
