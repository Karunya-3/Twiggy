"""Security audit logging for authentication, cart, confirmation, and order events."""

import logging
from typing import Any

audit_logger = logging.getLogger("twiggy.audit")


def log_audit_event(
    action: str,
    *,
    user_id: str | None = None,
    resource_id: str | None = None,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
) -> None:
    """Emit a structured security audit log entry without sensitive secrets."""
    audit_logger.info(
        "action=%s outcome=%s user_id=%s resource_id=%s details=%s",
        action,
        outcome,
        user_id or "-",
        resource_id or "-",
        details or {},
    )
