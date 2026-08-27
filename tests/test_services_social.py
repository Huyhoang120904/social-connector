import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fakeredis.aioredis import FakeRedis

from app._sdk.social import OAuthTokens, PostContent, PostResult, PostStatus
from app.core.exceptions import SocialAuthError, SocialTokenError
from app.models.social_account import SocialAccount
from app.repositories.social_account import SocialAccountRepository
from app.services.social_service import STATE_PREFIX, SocialService


@pytest.fixture
async def redis():
    r = FakeRedis(decode_responses=True)
    yield r
    await r.aclose()


@pytest.fixture
def repo(session):
    return SocialAccountRepository(session)


@pytest.fixture
def service(repo, redis):
    return SocialService(repo, redis)


USER_ID = uuid.uuid4()
PLATFORM = "facebook"


class TestInitiateAuth:
    async def test_stores_state_in_redis(self, service, redis):
        with patch("app.services.social_service.get_connector") as mock_get:
            mock_connector = MagicMock()
            mock_connector.get_auth_url.return_value = "https://fb.com/auth"
            mock_get.return_value = mock_connector

            url = await service.initiate_auth(USER_ID, PLATFORM)

            assert url == "https://fb.com/auth"
            keys = await redis.keys(f"{STATE_PREFIX}*")
            assert len(keys) == 1
            stored = await redis.get(keys[0])
            assert stored == f"{USER_ID}:{PLATFORM}"

    async def test_state_expires_in_5_minutes(self, service, redis):
        with patch("app.services.social_service.get_connector") as mock_get:
            mock_connector = MagicMock()
            mock_connector.get_auth_url.return_value = "https://fb.com/auth"
            mock_get.return_value = mock_connector

            await service.initiate_auth(USER_ID, PLATFORM)

            keys = await redis.keys(f"{STATE_PREFIX}*")
            ttl = await redis.ttl(keys[0])
            assert ttl == 300

    async def test_passes_state_to_connector(self, service):
        with patch("app.services.social_service.get_connector") as mock_get:
            mock_connector = MagicMock()
            mock_connector.get_auth_url.return_value = "https://fb.com/auth"
            mock_get.return_value = mock_connector

            await service.initiate_auth(USER_ID, PLATFORM)

            call_args = mock_connector.get_auth_url.call_args
            state = call_args[0][0]
            assert len(state) > 10


class TestHandleCallback:
    async def test_valid_callback_upserts_account(self, service, redis, session):
        state = "test-state-123"
        await redis.set(
            f"{STATE_PREFIX}{state}",
            f"{USER_ID}:{PLATFORM}",
            ex=300,
        )

        with patch("app.services.social_service.get_connector") as mock_get:
            mock_connector = AsyncMock()
            mock_connector.exchange_code.return_value = OAuthTokens(
                access_token="new-access",
                refresh_token="new-refresh",
                expires_in=3600,
            )
            mock_get.return_value = mock_connector

            with patch.object(service, "_get_platform_user_id", return_value="fb-user-123"):
                with patch("app.repositories.social_account.encrypt_token", side_effect=lambda t: f"enc-{t}"):
                    result = await service.handle_callback(state, "auth-code", PLATFORM)

                    assert result == USER_ID
                    assert await redis.get(f"{STATE_PREFIX}{state}") is None

                    account = await service.repo.get_by_user_and_platform(USER_ID, PLATFORM)
                    assert account is not None
                    assert account.platform == PLATFORM
                    assert account.platform_user_id == "fb-user-123"

    async def test_invalid_state_raises(self, service):
        with pytest.raises(SocialAuthError, match="Invalid or expired state"):
            await service.handle_callback("bad-state", "code", PLATFORM)

    async def test_platform_mismatch_raises(self, service, redis):
        state = "test-state"
        await redis.set(f"{STATE_PREFIX}{state}", f"{USER_ID}:twitter", ex=300)

        with pytest.raises(SocialAuthError, match="State platform mismatch"):
            await service.handle_callback(state, "code", PLATFORM)

    async def test_exchange_failure_raises(self, service, redis):
        state = "test-state"
        await redis.set(f"{STATE_PREFIX}{state}", f"{USER_ID}:{PLATFORM}", ex=300)

        with patch("app.services.social_service.get_connector") as mock_get:
            mock_connector = AsyncMock()
            mock_connector.exchange_code.side_effect = Exception("exchange failed")
            mock_get.return_value = mock_connector

            with pytest.raises(SocialAuthError, match="Code exchange failed"):
                await service.handle_callback(state, "code", PLATFORM)


class TestPost:
    async def test_no_account_raises(self, service):
        content = PostContent(text="hello")
        with pytest.raises(SocialTokenError, match="No facebook account connected"):
            await service.post(USER_ID, PLATFORM, content)

    async def test_expired_no_refresh_raises(self, service, session):
        mock_account = MagicMock()
        mock_account.token_expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        mock_account.refresh_token = None

        with patch.object(service.repo, "get_decrypted", return_value=(mock_account, "token", None)):
            with patch("app.services.social_service.get_connector"):
                content = PostContent(text="hello")
                with pytest.raises(SocialTokenError, match="Token expired and no refresh token"):
                    await service.post(USER_ID, PLATFORM, content)

    async def test_successful_post(self, service, session):
        mock_account = MagicMock()
        mock_account.token_expires_at = None
        mock_account.refresh_token = None

        with patch.object(service.repo, "get_decrypted", return_value=(mock_account, "decrypted-access", None)):
            with patch("app.services.social_service.get_connector") as mock_get:
                mock_connector = AsyncMock()
                mock_connector.post.return_value = PostResult(
                    platform_post_id="post-123",
                    url="https://fb.com/post/123",
                    status=PostStatus.PUBLISHED,
                )
                mock_get.return_value = mock_connector

                content = PostContent(text="hello")
                result = await service.post(USER_ID, PLATFORM, content)

                assert result.platform_post_id == "post-123"
                assert result.url == "https://fb.com/post/123"
                mock_connector.post.assert_called_once()

    async def test_expired_with_refresh_refreshes_and_posts(self, service, session):
        mock_account = MagicMock()
        mock_account.platform_user_id = "fb-123"
        mock_account.token_expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        mock_account.refresh_token = "old-refresh"

        with patch.object(service.repo, "get_decrypted", return_value=(mock_account, "old-access", "old-refresh")):
            with patch("app.services.social_service.get_connector") as mock_get:
                mock_connector = AsyncMock()
                mock_connector.refresh_token.return_value = OAuthTokens(
                    access_token="new-access",
                    refresh_token="new-refresh",
                    expires_in=3600,
                )
                mock_connector.post.return_value = PostResult(
                    platform_post_id="post-456",
                    status=PostStatus.PUBLISHED,
                )
                mock_get.return_value = mock_connector

                with patch.object(service.repo, "upsert_by_user_and_platform", new_callable=AsyncMock):
                    content = PostContent(text="hello")
                    result = await service.post(USER_ID, PLATFORM, content)

                    assert result.platform_post_id == "post-456"
                    mock_connector.refresh_token.assert_called_once()
                    service.repo.upsert_by_user_and_platform.assert_called_once()

    async def test_refresh_failure_raises(self, service, session):
        mock_account = MagicMock()
        mock_account.platform_user_id = "fb-123"
        mock_account.token_expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        mock_account.refresh_token = "old-refresh"

        with patch.object(service.repo, "get_decrypted", return_value=(mock_account, "old-access", "old-refresh")):
            with patch("app.services.social_service.get_connector") as mock_get:
                mock_connector = AsyncMock()
                mock_connector.refresh_token.side_effect = Exception("refresh failed")
                mock_get.return_value = mock_connector

                content = PostContent(text="hello")
                with pytest.raises(SocialTokenError, match="Token refresh failed"):
                    await service.post(USER_ID, PLATFORM, content)
