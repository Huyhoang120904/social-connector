from datetime import datetime, timedelta, timezone
from typing import ClassVar

import httpx

from app._sdk.social import (
    OAuthTokens,
    PostContent,
    PostResult,
    PostStatus,
    PostType,
    register_connector,
)
from app._sdk.social.base import SocialConnector
from app.core.config import settings
from app.core.exceptions import SocialAuthError, SocialPostError, SocialTokenError

TIKTOK_AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TIKTOK_API = "https://open.tiktokapis.com/v2"


class TikTokConnector(SocialConnector):
    platform: ClassVar[str] = "tiktok"

    def get_auth_url(self, state: str) -> str:
        scopes = "user.info.basic,video.publish"
        params = {
            "client_key": settings.tiktok_client_key,
            "scope": scopes,
            "response_type": "code",
            "state": state,
            "redirect_uri": settings.social_auth_success_url,
        }
        query = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{TIKTOK_AUTH_URL}?{query}"

    async def exchange_code(self, code: str, redirect_uri: str) -> OAuthTokens:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{TIKTOK_API}/oauth/token/",
                data={
                    "client_key": settings.tiktok_client_key,
                    "client_secret": settings.tiktok_client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                },
            )
            if resp.status_code != 200:
                raise SocialAuthError(f"TikTok code exchange failed: {resp.text}")
            data = resp.json().get("data", {})
            return OAuthTokens(
                access_token=data["access_token"],
                refresh_token=data.get("refresh_token"),
                expires_in=data.get("expires_in"),
            )

    async def refresh_token(self, refresh_token: str) -> OAuthTokens:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{TIKTOK_API}/oauth/token/",
                data={
                    "client_key": settings.tiktok_client_key,
                    "client_secret": settings.tiktok_client_secret,
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
            )
            if resp.status_code != 200:
                raise SocialTokenError(f"TikTok token refresh failed: {resp.text}")
            data = resp.json().get("data", {})
            return OAuthTokens(
                access_token=data["access_token"],
                refresh_token=data.get("refresh_token"),
                expires_in=data.get("expires_in"),
            )

    async def post(self, tokens: OAuthTokens, content: PostContent) -> PostResult:
        if not content.media:
            raise SocialPostError("TikTok requires at least one media item")

        video_item = next((m for m in content.media if m.type.value == "video"), None)
        if not video_item:
            raise SocialPostError("TikTok requires a video for posting")

        async with httpx.AsyncClient() as client:
            # Step 1: Init upload
            init_resp = await client.post(
                f"{TIKTOK_API}/post/publish/inbox/video/init/",
                headers={"Authorization": f"Bearer {tokens.access_token}"},
                json={
                    "post_info": {
                        "title": content.text or "",
                        "privacy_level": "PUBLIC_TO_EVERYONE",
                        "disable_duet": False,
                        "disable_comment": False,
                        "disable_stitch": False,
                    },
                    "source_info": {
                        "source": "FILE_UPLOAD",
                        "video_size": 0,  # will be updated
                    },
                },
            )
            if init_resp.status_code != 200:
                raise SocialPostError(f"TikTok init failed: {init_resp.text}")
            init_data = init_resp.json().get("data", {})
            upload_url = init_data.get("upload_url")
            publish_id = init_data.get("publish_id")

            # Step 2: Upload video
            if upload_url:
                upload_resp = await client.put(
                    upload_url,
                    content=video_item.url.encode(),
                    headers={"Content-Type": "video/mp4"},
                )
                if upload_resp.status_code not in (200, 201):
                    raise SocialPostError(f"TikTok upload failed: {upload_resp.text}")

            return PostResult(platform_post_id=publish_id or "pending")


register_connector(TikTokConnector())
