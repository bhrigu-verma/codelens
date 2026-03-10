"""Auth endpoint integration tests."""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient


pytestmark = pytest.mark.asyncio


class TestAuth:
    async def test_register_and_login(self, client: AsyncClient):
        # Register
        reg_resp = await client.post(
            "/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser",
                "full_name": "Test User",
                "password": "SecurePass123!",
                "org_name": "TestOrg",
                "org_slug": "testorg",
            },
        )
        assert reg_resp.status_code in (200, 201), reg_resp.text
        data = reg_resp.json()
        assert "access_token" in data
        assert "refresh_token" in data

    async def test_login_wrong_password(self, client: AsyncClient):
        # First register
        await client.post(
            "/auth/register",
            json={
                "email": "login_test@example.com",
                "username": "logintest",
                "full_name": "Login Test",
                "password": "CorrectPass123!",
                "org_name": "LoginOrg",
                "org_slug": "loginorg",
            },
        )
        # Wrong password
        resp = await client.post(
            "/auth/login",
            json={"email": "login_test@example.com", "password": "WrongPass!"},
        )
        assert resp.status_code == 401

    async def test_get_me_without_token(self, client: AsyncClient):
        resp = await client.get("/auth/me")
        assert resp.status_code in (401, 403, 422)

    async def test_get_me_with_token(self, client: AsyncClient):
        # Register
        reg = await client.post(
            "/auth/register",
            json={
                "email": "me_test@example.com",
                "username": "metest",
                "full_name": "Me Test",
                "password": "SecurePass123!",
                "org_name": "MeOrg",
                "org_slug": "meorg",
            },
        )
        token = reg.json()["access_token"]

        resp = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        me = resp.json()
        assert me["email"] == "me_test@example.com"

    async def test_refresh_token(self, client: AsyncClient):
        reg = await client.post(
            "/auth/register",
            json={
                "email": "refresh_test@example.com",
                "username": "refreshtest",
                "full_name": "Refresh Test",
                "password": "SecurePass123!",
                "org_name": "RefreshOrg",
                "org_slug": "refreshorg",
            },
        )
        refresh_token = reg.json()["refresh_token"]

        resp = await client.post(
            "/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        # New tokens should be different
        assert data["refresh_token"] != refresh_token
