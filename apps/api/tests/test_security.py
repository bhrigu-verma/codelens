"""Unit tests for security utilities (JWT, Argon2)."""
from __future__ import annotations

import pytest
from datetime import timedelta

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.core.exceptions import InvalidTokenError


class TestPasswordHashing:
    def test_hash_and_verify(self):
        pwd = "SuperSecret123!"
        hashed = hash_password(pwd)
        assert hashed != pwd
        assert verify_password(pwd, hashed)

    def test_wrong_password_fails(self):
        hashed = hash_password("correct")
        assert not verify_password("wrong", hashed)

    def test_hash_is_deterministic_but_not_same(self):
        """Argon2 includes salt — same password hashes differently."""
        h1 = hash_password("test")
        h2 = hash_password("test")
        assert h1 != h2
        assert verify_password("test", h1)
        assert verify_password("test", h2)


class TestJWT:
    def test_access_token_roundtrip(self):
        token = create_access_token("user-123", "org-456", "developer")
        payload = decode_token(token)
        assert payload["sub"] == "user-123"
        assert payload["org"] == "org-456"
        assert payload["role"] == "developer"
        assert payload["type"] == "access"

    def test_refresh_token_roundtrip(self):
        token = create_refresh_token("user-123")
        payload = decode_token(token, expected_type="refresh")
        assert payload["sub"] == "user-123"
        assert payload["type"] == "refresh"

    def test_wrong_token_type_raises(self):
        access = create_access_token("user-123", "org-456", "owner")
        with pytest.raises(InvalidTokenError):
            decode_token(access, expected_type="refresh")

    def test_invalid_token_raises(self):
        with pytest.raises(InvalidTokenError):
            decode_token("not.a.valid.token")

    def test_tampered_token_raises(self):
        token = create_access_token("user-123", "org-456", "owner")
        parts = token.split(".")
        tampered = parts[0] + "." + parts[1] + "." + "invalidsignature"
        with pytest.raises(InvalidTokenError):
            decode_token(tampered)
