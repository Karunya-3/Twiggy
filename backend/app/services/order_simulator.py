"""Idempotent order lifecycle simulator."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.core.config import get_settings
from app.repositories.order_repo import OrderRepository
from app.services.preference_service import PreferenceService

SIMULATION_TRANSITIONS: tuple[tuple[str, str, str], ...] = (
    ("PLACED", "ACCEPTED", "Restaurant accepted the order."),
    ("ACCEPTED", "PREPARING", "Kitchen is preparing the order."),
    ("PREPARING", "OUT_FOR_DELIVERY", "Delivery partner picked up the order."),
    ("OUT_FOR_DELIVERY", "DELIVERED", "Order delivered to customer."),
)


class OrderSimulator:
    """Advances an order through lifecycle stages idempotently."""

    def __init__(
        self,
        order_repo: OrderRepository,
        preference_service: PreferenceService | None = None,
    ) -> None:
        self.order_repo = order_repo
        self.preference_service = preference_service

    async def advance_once(
        self, order_id: str, expected_from: str, to_status: str, message: str
    ) -> bool:
        """Atomically advance an order one step; returns False if already advanced or cancelled."""
        now = datetime.now(timezone.utc)
        updated = await self.order_repo.transition_status_atomic(
            order_id,
            allowed_from=[expected_from],
            to_status=to_status,
            updated_at=now,
        )
        if updated is None:
            return False
        await self.order_repo.add_event(order_id, to_status, message, now)
        if to_status == "DELIVERED" and self.preference_service is not None:
            await self.preference_service.record_delivered_order(updated)
        return True

    async def simulate_order(
        self, order_id: str, *, step_delay_seconds: float | None = None
    ) -> str:
        """Run full simulation for an order with configurable delays."""
        delay = (
            step_delay_seconds
            if step_delay_seconds is not None
            else get_settings().SIMULATOR_STEP_DELAY_SECONDS
        )
        for from_status, to_status, message in SIMULATION_TRANSITIONS:
            if delay > 0:
                await asyncio.sleep(delay)
            current = await self.order_repo.get_order_by_id(order_id)
            if current is None or current["status"] in {"CANCELLED", "DELIVERED"}:
                break
            await self.advance_once(order_id, from_status, to_status, message)

        final = await self.order_repo.get_order_by_id(order_id)
        return str(final["status"]) if final else "UNKNOWN"
