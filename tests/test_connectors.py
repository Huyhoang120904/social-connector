import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app._sdk.social import (
    OAuthTokens,
    PostContent,
    PostResult,
    PostStatus,
    PostType,
    MediaItem,
    MediaType,
    get_connector,
    _registry,
)
from app.core.exceptions import SocialAuthError, SocialPostError, SocialTokenError


@pytest.fixture(autouse=True)
def _clean_registry():
    """Ensure registry is clean between tests."""
    _registry.clear()
    yield
    _registry.clear()


@pytest.fixture(autouse=True)
def _register_connectors():
    """Re-register connectors after registry is cleared."""
    from app._sdk.social import register_connector
    from app.integrations.social_connector.facebook import FacebookGraphConnector
    from app.integrations.social_connector.instagram import InstagramGraphConnector
    from app.integrations.social_connector.tiktok import TikTokConnector

    register_connector(FacebookGraphConnector())
    register_connector(InstagramGraphConnector())
    register_connector(TikTokConnector())
    yield


# --- Registration tests ---


def test_facebook_registered():
    conn = get_connector("facebook")
    assert conn.__class__.__name__ == "FacebookGraphConnector"


def test_instagram_registered():
    conn = get_connector("instagram")
    assert conn.__class__.__name__ == "InstagramGraphConnector"


def test_tiktok_registered():
    conn = get_connector("tiktok")
    assert conn.__class__.__name__ == "TikTokConnector"


# --- Facebook connector tests ---


class TestFacebookAuthUrl:
    def test_contains_client_id(self):
        conn = get_connector("facebook")
        url = conn.get_auth_url("test_state")
        assert "client_id=" in url
        assert "state=test_state" in url

    def test_contains_scopes(self):
        conn = get_connector("facebook")
        url = conn.get_auth_url("state")
        assert "pages_show_list" in url
        assert "pages_manage_posts" in url


class TestFacebookExchangeCode:
    @pytest.mark.asyncio
    async def test_success(self):
        conn = get_connector("facebook")
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "access_token": "user_token_123",
            "expires_in": 3600,
        }
        with patch("app.integrations.social_connector.facebook.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            result = await conn.exchange_code("auth_code", "http://redirect")
            assert result.access_token == "user_token_123"
            assert result.expires_in == 3600

    @pytest.mark.asyncio
    async def test_failure_raises(self):
        conn = get_connector("facebook")
        mock_resp = MagicMock()
        mock_resp.status_code = 400
        mock_resp.text = "invalid code"
        with patch("app.integrations.social_connector.facebook.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            with pytest.raises(SocialAuthError):
                await conn.exchange_code("bad_code", "http://redirect")


class TestFacebookRefreshToken:
    @pytest.mark.asyncio
    async def test_raises(self):
        conn = get_connector("facebook")
        with pytest.raises(SocialTokenError):
            await conn.refresh_token("some_token")


class TestFacebookPost:
    @pytest.mark.asyncio
    async def test_story_raises(self):
        conn = get_connector("facebook")
        content = PostContent(text="hi", post_type=PostType.STORY)
        tokens = OAuthTokens(access_token="tok")
        with pytest.raises(SocialPostError, match="Instagram connector"):
            await conn.post(tokens, content)

    @pytest.mark.asyncio
    async def test_no_pages_raises(self):
        conn = get_connector("facebook")
        content = PostContent(text="hello")
        tokens = OAuthTokens(access_token="tok")

        mock_accounts_resp = MagicMock()
        mock_accounts_resp.status_code = 200
        mock_accounts_resp.json.return_value = {"data": []}

        with patch("app.integrations.social_connector.facebook.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_accounts_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            with pytest.raises(SocialAuthError, match="No Facebook Page"):
                await conn.post(tokens, content)

    @pytest.mark.asyncio
    async def test_text_post_success(self):
        conn = get_connector("facebook")
        content = PostContent(text="hello world")
        tokens = OAuthTokens(access_token="user_tok")

        mock_accounts_resp = MagicMock()
        mock_accounts_resp.status_code = 200
        mock_accounts_resp.json.return_value = {
            "data": [{"access_token": "page_tok", "id": "123"}]
        }
        mock_feed_resp = MagicMock()
        mock_feed_resp.status_code = 200
        mock_feed_resp.json.return_value = {"id": "post_456"}

        with patch("app.integrations.social_connector.facebook.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_accounts_resp)
            mock_client.post = AsyncMock(return_value=mock_feed_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            result = await conn.post(tokens, content)
            assert result.platform_post_id == "post_456"


# --- Instagram connector tests ---


class TestInstagramAuthUrl:
    def test_contains_scopes(self):
        conn = get_connector("instagram")
        url = conn.get_auth_url("state")
        assert "instagram_basic" in url
        assert "instagram_content_publish" in url


class TestInstagramExchangeCode:
    @pytest.mark.asyncio
    async def test_success(self):
        conn = get_connector("instagram")
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"access_token": "ig_token", "expires_in": 3600}
        with patch("app.integrations.social_connector.instagram.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            result = await conn.exchange_code("code", "http://redirect")
            assert result.access_token == "ig_token"


class TestInstagramRefreshToken:
    @pytest.mark.asyncio
    async def test_raises(self):
        conn = get_connector("instagram")
        with pytest.raises(SocialTokenError):
            await conn.refresh_token("tok")


class TestInstagramPost:
    @pytest.mark.asyncio
    async def test_no_media_raises(self):
        conn = get_connector("instagram")
        content = PostContent(text="hello")
        tokens = OAuthTokens(access_token="tok")
        with pytest.raises(SocialPostError, match="requires at least one media"):
            await conn.post(tokens, content)


# --- TikTok connector tests ---


class TestTikTokAuthUrl:
    def test_contains_client_key(self):
        conn = get_connector("tiktok")
        url = conn.get_auth_url("my_state")
        assert "client_key=" in url
        assert "state=my_state" in url
        assert "video.publish" in url


class TestTikTokExchangeCode:
    @pytest.mark.asyncio
    async def test_success(self):
        conn = get_connector("tiktok")
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "data": {
                "access_token": "tt_tok",
                "refresh_token": "tt_ref",
                "expires_in": 7200,
            }
        }
        with patch("app.integrations.social_connector.tiktok.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=mock_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            result = await conn.exchange_code("code", "http://redir")
            assert result.access_token == "tt_tok"
            assert result.refresh_token == "tt_ref"

    @pytest.mark.asyncio
    async def test_failure_raises(self):
        conn = get_connector("tiktok")
        mock_resp = MagicMock()
        mock_resp.status_code = 400
        mock_resp.text = "bad code"
        with patch("app.integrations.social_connector.tiktok.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=mock_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            with pytest.raises(SocialAuthError):
                await conn.exchange_code("bad", "http://redir")


class TestTikTokRefreshToken:
    @pytest.mark.asyncio
    async def test_success(self):
        conn = get_connector("tiktok")
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "data": {
                "access_token": "new_tok",
                "refresh_token": "new_ref",
                "expires_in": 7200,
            }
        }
        with patch("app.integrations.social_connector.tiktok.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=mock_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            result = await conn.refresh_token("old_ref")
            assert result.access_token == "new_tok"

    @pytest.mark.asyncio
    async def test_failure_raises(self):
        conn = get_connector("tiktok")
        mock_resp = MagicMock()
        mock_resp.status_code = 400
        mock_resp.text = "refresh failed"
        with patch("app.integrations.social_connector.tiktok.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=mock_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            with pytest.raises(SocialTokenError):
                await conn.refresh_token("bad_ref")


class TestTikTokPost:
    @pytest.mark.asyncio
    async def test_no_media_raises(self):
        conn = get_connector("tiktok")
        content = PostContent(text="hi")
        tokens = OAuthTokens(access_token="tok")
        with pytest.raises(SocialPostError, match="requires at least one media"):
            await conn.post(tokens, content)

    @pytest.mark.asyncio
    async def test_no_video_raises(self):
        conn = get_connector("tiktok")
        content = PostContent(
            text="hi",
            media=[MediaItem(url="http://img.jpg", type=MediaType.IMAGE)],
        )
        tokens = OAuthTokens(access_token="tok")
        with pytest.raises(SocialPostError, match="requires a video"):
            await conn.post(tokens, content)

    @pytest.mark.asyncio
    async def test_init_failure_raises(self):
        conn = get_connector("tiktok")
        content = PostContent(
            text="hi",
            media=[MediaItem(url="http://vid.mp4", type=MediaType.VIDEO)],
        )
        tokens = OAuthTokens(access_token="tok")
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        mock_resp.text = "server error"
        with patch("app.integrations.social_connector.tiktok.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=mock_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            with pytest.raises(SocialPostError, match="TikTok init failed"):
                await conn.post(tokens, content)

    @pytest.mark.asyncio
    async def test_video_upload_success(self):
        conn = get_connector("tiktok")
        content = PostContent(
            text="my video",
            media=[MediaItem(url="http://vid.mp4", type=MediaType.VIDEO)],
        )
        tokens = OAuthTokens(access_token="tok")
        mock_init_resp = MagicMock()
        mock_init_resp.status_code = 200
        mock_init_resp.json.return_value = {
            "data": {
                "upload_url": "https://upload.tiktok.com/abc",
                "publish_id": "pub_123",
            }
        }
        mock_upload_resp = MagicMock()
        mock_upload_resp.status_code = 200
        with patch("app.integrations.social_connector.tiktok.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=mock_init_resp)
            mock_client.put = AsyncMock(return_value=mock_upload_resp)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_cls.return_value = mock_client
            result = await conn.post(tokens, content)
            assert result.platform_post_id == "pub_123"
