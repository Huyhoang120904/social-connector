import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app._sdk.social.schemas import PostStatus
from app.deps import get_social_service


@pytest.fixture(autouse=True)
def _clear_overrides(_app):
    """Clear DI overrides after each test."""
    yield
    _app.dependency_overrides.clear()


async def _register_and_login(client) -> str:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "social-api@test.com", "password": "longenough1", "full_name": "Test"},
    )
    assert reg.status_code == 201
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "social-api@test.com", "password": "longenough1"},
    )
    return login.json()["access_token"]


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


class TestInitiateAuthEndpoint:
    async def test_returns_redirect_url(self, _app, client):
        token = await _register_and_login(client)
        mock_service = AsyncMock()
        mock_service.initiate_auth.return_value = "https://fb.com/oauth"
        _app.dependency_overrides[get_social_service] = lambda: mock_service

        resp = await client.get(
            "/api/v1/social/facebook/auth",
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        assert resp.json()["redirect_url"] == "https://fb.com/oauth"

    async def test_requires_auth(self, client):
        resp = await client.get("/api/v1/social/facebook/auth")
        assert resp.status_code == 401


class TestCallbackEndpoint:
    async def test_success_redirects(self, _app, client):
        mock_service = AsyncMock()
        mock_service.handle_callback.return_value = uuid.uuid4()
        _app.dependency_overrides[get_social_service] = lambda: mock_service

        resp = await client.get(
            "/api/v1/social/facebook/callback?code=abc&state=xyz",
            follow_redirects=False,
        )
        assert resp.status_code == 307
        assert "platform=facebook" in resp.headers["location"]

    async def test_auth_error_redirects_to_error(self, _app, client):
        from app.core.exceptions import SocialAuthError

        mock_service = AsyncMock()
        mock_service.handle_callback.side_effect = SocialAuthError("bad state")
        _app.dependency_overrides[get_social_service] = lambda: mock_service

        resp = await client.get(
            "/api/v1/social/facebook/callback?code=abc&state=xyz",
            follow_redirects=False,
        )
        assert resp.status_code == 307
        assert "error=" in resp.headers["location"]


class TestPostEndpoint:
    async def test_create_post(self, _app, client):
        token = await _register_and_login(client)
        mock_service = AsyncMock()
        mock_result = MagicMock()
        mock_result.platform_post_id = "post-999"
        mock_result.url = "https://fb.com/post/999"
        mock_result.status = PostStatus.PUBLISHED
        mock_service.post.return_value = mock_result
        _app.dependency_overrides[get_social_service] = lambda: mock_service

        resp = await client.post(
            "/api/v1/social/post",
            json={"platform": "facebook", "text": "Hello world"},
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["platform_post_id"] == "post-999"
        assert data["url"] == "https://fb.com/post/999"
        assert data["status"] == "published"

    async def test_create_post_with_media(self, _app, client):
        token = await _register_and_login(client)
        mock_service = AsyncMock()
        mock_result = MagicMock()
        mock_result.platform_post_id = "post-888"
        mock_result.url = None
        mock_result.status = PostStatus.PENDING
        mock_service.post.return_value = mock_result
        _app.dependency_overrides[get_social_service] = lambda: mock_service

        resp = await client.post(
            "/api/v1/social/post",
            json={
                "platform": "instagram",
                "text": "Check this out",
                "media_url": "https://example.com/img.jpg",
                "media_type": "image",
                "post_type": "reel",
            },
            headers=_auth_header(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["platform_post_id"] == "post-888"
        assert data["status"] == "pending"

    async def test_requires_auth(self, client):
        resp = await client.post(
            "/api/v1/social/post",
            json={"platform": "facebook", "text": "hi"},
        )
        assert resp.status_code == 401

    async def test_validation_error(self, client):
        token = await _register_and_login(client)
        resp = await client.post(
            "/api/v1/social/post",
            json={},
            headers=_auth_header(token),
        )
        assert resp.status_code == 422
