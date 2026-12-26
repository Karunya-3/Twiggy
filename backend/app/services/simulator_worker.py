"""Background worker launcher for the idempotent order simulator."""

from __future__ import annotations

import asyncio
import logging

from app.database.connection import get_database
from app.repositories.order_repo import OrderRepository
from app.repositories.preference_repo import PreferenceRepository
from app.repositories.restaurant_repo import RestaurantRepository
from app.services.order_simulator import OrderSimulator
from app.services.preference_service import PreferenceService

logger = logging.getLogger(__name__)
_active_tasks: set[asyncio.Task[str]] = set()


def schedule_order_simulation(order_id: str) -> None:
    """Schedule non-blocking order simulation in the running event loop."""
    try:
        db = get_database()
    except RuntimeError:
        logger.debug("Skipping background simulation for %s (DB not initialized)", order_id)
        return

    pref_service = PreferenceService(
        PreferenceRepository(db), RestaurantRepository(db)
    )
    simulator = OrderSimulator(OrderRepository(db), preference_service=pref_service)

    async def _run() -> str:
        try:
            return await simulator.simulate_order(order_id)
        except Exception as exc:  # pragma: no cover
            logger.exception("Order simulation failed for %s: %s", order_id, exc)
            return "ERROR"

    task = asyncio.create_task(_run())
    _active_tasks.add(task)
    task.add_done_callback(_active_tasks.discard)
