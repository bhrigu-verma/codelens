"""JWT + Argon2 security utilities."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import structlog
from passlib.context import CryptContext

from app.config import get_settings
from app.core.exceptions import InvalidTokenError

logger = structlog.get_logger(__name__)

# Argon2 password hashing (modern, memory-hard)
_pwd_context = CryptContext(
    schemes=["argon2"],
    deprecated="auto",
    argon2__memory_cost=65536,   # 64 MiB
    argon2__time_cost=3,
    argon2__parallelism=4,
)


def hash_password(plain: str) -> str:
    """Hash a password with Argon2."""
    return _pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plain password against an Argon2 hash."""
    return _pwd_context.verify(plain, hashed)


def needs_rehash(hashed: str) -> bool:
    """Check if a hash needs upgrading to newer params."""
    return _pwd_context.needs_update(hashed)


def _create_token(
    data: dict[str, Any],
    expires_delta: timedelta,
    token_type: str = "access",
) -> str:
    settings = get_settings()
    payload = {
        **data,
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + expires_delta,
        "type": token_type,
        "jti": secrets.token_urlsafe(16),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(user_id: str, org_id: str, role: str) -> str:
    settings = get_settings()
    return _create_token(
        data={"sub": user_id, "org": org_id, "role": role},
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
        token_type="access",
    )


def create_refresh_token(user_id: str) -> str:
    settings = get_settings()
    return _create_token(
        data={"sub": user_id},
        expires_delta=timedelta(days=settings.refresh_token_expire_days),
        token_type="refresh",
    )


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    """Decode and validate a JWT token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"verify_exp": True},
        )
    except jwt.ExpiredSignatureError:
        raise InvalidTokenError("Token has expired")
    except jwt.PyJWTError as e:
        raise InvalidTokenError(f"Token validation failed: {e}")

    if payload.get("type") != expected_type:
        raise InvalidTokenError(f"Expected {expected_type} token, got {payload.get('type')}")

    return payload


def generate_api_key() -> tuple[str, str]:
    """Generate a new API key and its hash. Returns (raw_key, hash)."""
    raw_key = f"cl_{secrets.token_urlsafe(32)}"
    key_hash = hash_password(raw_key)
    return raw_key, key_hash


def verify_api_key(raw_key: str, stored_hash: str) -> bool:
    """Verify an API key against its stored hash."""
    return verify_password(raw_key, stored_hash)
