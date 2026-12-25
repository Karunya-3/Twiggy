"""Cryptographic password hashing (Argon2id), JWT signing, and secure token helpers."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings

_password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def generate_secure_id(prefix: str = "", nbytes: int = 16) -> str:
    """Generate a cryptographically secure URL-safe identifier."""
    token = secrets.token_urlsafe(nbytes)
    return f"{prefix}{token}" if prefix else token


def hash_confirmation_id(confirmation_id: str) -> str:
    """Hash a confirmation ID using SHA-256 for storage."""
    return hashlib.sha256(confirmation_id.encode("utf-8")).hexdigest()


def create_access_token(
    user_id: str,
    *,
    is_eval: bool = False,
    expires_minutes: int | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed HS256 JWT access token and return (token, jti, expires_at)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    ttl = expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    expires_at = now + timedelta(minutes=ttl)
    jti = secrets.token_hex(16)

    payload: dict[str, Any] = {
        "sub": user_id,
        "jti": jti,
        "type": "access",
        "is_eval": is_eval,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")
    return token, jti, expires_at


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a signed JWT access token."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.JWT_SECRET,
        algorithms=["HS256"],
        options={"require": ["sub", "jti", "exp", "iat"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload
