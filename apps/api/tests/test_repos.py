"""Repository endpoint integration tests."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def _auth_headers(client: AsyncClient, suffix: str = "") -> dict:
    """Register a user and return Bearer auth headers."""
    resp = await client.post(
        "/auth/register",
        json={
            "email": f"repos_user{suffix}@example.com",
            "username": f"reposuser{suffix}",
            "full_name": "Repos User",
            "password": "SecurePass123!",
            "org_name": f"ReposOrg{suffix}",
            "org_slug": f"reposorg{suffix}",
        },
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


class TestRepos:
    async def test_add_repo(self, client: AsyncClient):
        headers = await _auth_headers(client, "1")
        resp = await client.post(
            "/repos",
            json={"url": "https://github.com/example/demo", "name": "demo"},
            headers=headers,
        )
        assert resp.status_code in (200, 201), resp.text
        data = resp.json()
        assert data["url"] == "https://github.com/example/demo"
        assert "id" in data

    async def test_list_repos_empty(self, client: AsyncClient):
        headers = await _auth_headers(client, "2")
        resp = await client.get("/repos", headers=headers)
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_list_repos_after_add(self, client: AsyncClient):
        headers = await _auth_headers(client, "3")
        await client.post(
            "/repos",
            json={"url": "https://github.com/example/myrepo", "name": "myrepo"},
            headers=headers,
        )
        resp = await client.get("/repos", headers=headers)
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    async def test_get_repo_by_id(self, client: AsyncClient):
        headers = await _auth_headers(client, "4")
        add = await client.post(
            "/repos",
            json={"url": "https://github.com/example/getrepo", "name": "getrepo"},
            headers=headers,
        )
        repo_id = add.json()["id"]
        resp = await client.get(f"/repos/{repo_id}", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["id"] == repo_id

    async def test_get_nonexistent_repo(self, client: AsyncClient):
        headers = await _auth_headers(client, "5")
        resp = await client.get("/repos/nonexistent-id", headers=headers)
        assert resp.status_code == 404

    async def test_delete_repo(self, client: AsyncClient):
        headers = await _auth_headers(client, "6")
        add = await client.post(
            "/repos",
            json={"url": "https://github.com/example/delrepo", "name": "delrepo"},
            headers=headers,
        )
        repo_id = add.json()["id"]
        del_resp = await client.delete(f"/repos/{repo_id}", headers=headers)
        assert del_resp.status_code in (200, 204)
        # Should 404 after deletion
        get_resp = await client.get(f"/repos/{repo_id}", headers=headers)
        assert get_resp.status_code == 404

    async def test_cannot_access_other_users_repo(self, client: AsyncClient):
        headers_a = await _auth_headers(client, "7")
        headers_b = await _auth_headers(client, "8")
        add = await client.post(
            "/repos",
            json={"url": "https://github.com/example/private", "name": "private"},
            headers=headers_a,
        )
        repo_id = add.json()["id"]
        resp = await client.get(f"/repos/{repo_id}", headers=headers_b)
        assert resp.status_code in (403, 404)
