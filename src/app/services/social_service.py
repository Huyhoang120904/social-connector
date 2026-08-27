import secrets
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import redis.asyncio as aioredis

from app._sdk.social import get_connector, OAuthTokens, PostContent, PostResult
from app.core.config import settings
from app.core.exceptions import SocialAuthError, SocialTokenError
from app.repositories.social_account import SocialAccountRepository

STATE_PREFIX = "social_state:"


class SocialService:
    def __init__(self, repo: SocialAccountRepository, redis: aioredis.Redis):
        self.repo = repo
        self.redis = redis

    async def initiate_auth(self, user_id: uuid.UUID, platform: str) -> str:
        """Generate OAuth state and return redirect URL."""
        connector = get_connector(platform)
        state = secrets.token_urlsafe(32)
        await self.redis.set(
            STATE_PREFIX + state,
            f"{user_id}:{platform}",
            ex=300,  # 5 minutes
        )
        return connector.get_auth_url(state)

    async def handle_callback(
        self, state: str, code: str, platform: str
    ) -> uuid.UUID:
        """Validate state, exchange code, upsert account. Returns user_id."""
        key = STATE_PREFIX + state
        raw = await self.redis.get(key)
        if raw is None:
            raise SocialAuthError("Invalid or expired state")
        await self.redis.delete(key)

        stored_user_id, stored_platform = raw.split(":")
        if stored_platform != platform:
            raise SocialAuthError("State platform mismatch")

        connector = get_connector(platform)
        try:
            tokens = await connector.exchange_code(code, settings.social_auth_success_url)
        except Exception as err:
            raise SocialAuthError(f"Code exchange failed: {err}") from err

        user_id = uuid.UUID(stored_user_id)
        expires_at = None
        if tokens.expires_in:
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=tokens.expires_in)

        platform_user_id = await self._get_platform_user_id(platform, tokens)

        # upsert_by_user_and_platform handles encryption internally
        await self.repo.upsert_by_user_and_platform(
            user_id=user_id,
            platform=platform,
            platform_user_id=platform_user_id,
            access_token=tokens.access_token,
            refresh_token=tokens.refresh_token,
            token_expires_at=expires_at,
        )
        return user_id

    async def post(
        self,
        user_id: uuid.UUID,
        platform: str,
        content: PostContent,
    ) -> PostResult:
        """Post content to a connected social account."""
        result = await self.repo.get_decrypted(user_id, platform)
        if result is None:
            raise SocialTokenError(f"No {platform} account connected")

        account, access_token, refresh_token = result
        connector = get_connector(platform)
        tokens = OAuthTokens(
            access_token=access_token,
            refresh_token=refresh_token,
        )

        # Refresh if expired
        if account.token_expires_at and account.token_expires_at < datetime.now(timezone.utc):
            if tokens.refresh_token:
                try:
                    new_tokens = await connector.refresh_token(tokens.refresh_token)
                    tokens.access_token = new_tokens.access_token
                    tokens.refresh_token = new_tokens.refresh_token or tokens.refresh_token
                    await self.repo.upsert_by_user_and_platform(
                        user_id=user_id,
                        platform=platform,
                        platform_user_id=account.platform_user_id,
                        access_token=new_tokens.access_token,
                        refresh_token=new_tokens.refresh_token or tokens.refresh_token,
                        token_expires_at=(
                            datetime.now(timezone.utc) + timedelta(seconds=new_tokens.expires_in)
                            if new_tokens.expires_in
                            else None
                        ),
                    )
                except Exception:
                    raise SocialTokenError("Token refresh failed. Re-authorize.")
            else:
                raise SocialTokenError("Token expired and no refresh token available")

        return await connector.post(tokens, content)

    async def _get_platform_user_id(self, platform: str, tokens: OAuthTokens) -> str:
        """Get platform-specific user ID from tokens."""
        if platform == "facebook":
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://graph.facebook.com/v19.0/me",
                    params={"access_token": tokens.access_token},
                )
                return resp.json().get("id", "unknown")
        elif platform == "instagram":
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://graph.facebook.com/v19.0/me/accounts",
                    params={"access_token": tokens.access_token},
                )
                pages = resp.json().get("data", [])
                if pages:
                    ig_resp = await client.get(
                        f"https://graph.facebook.com/v19.0/{pages[0]['id']}?fields=instagram_business_account",
                        params={"access_token": tokens.access_token},
                    )
                    ig_data = ig_resp.json().get("instagram_business_account", {})
                    return ig_data.get("id", "unknown")
        elif platform == "tiktok":
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://open.tiktokapis.com/v2/user/info/",
                    headers={"Authorization": f"Bearer {tokens.access_token}"},
                )
                return resp.json().get("data", {}).get("user", {}).get("open_id", "unknown")
        return "unknown"
