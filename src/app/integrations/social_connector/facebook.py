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

GRAPH_API = "https://graph.facebook.com/v19.0"


class FacebookGraphConnector(SocialConnector):
    platform: ClassVar[str] = "facebook"

    def get_auth_url(self, state: str) -> str:
        scopes = "pages_show_list,pages_read_engagement,pages_manage_posts"
        return (
            f"https://www.facebook.com/v19.0/dialog/oauth"
            f"?client_id={settings.facebook_client_id}"
            f"&redirect_uri={settings.social_auth_success_url}"
            f"&scope={scopes}"
            f"&state={state}"
        )

    async def exchange_code(self, code: str, redirect_uri: str) -> OAuthTokens:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{GRAPH_API}/oauth/access_token",
                params={
                    "client_id": settings.facebook_client_id,
                    "client_secret": settings.facebook_client_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            if resp.status_code != 200:
                raise SocialAuthError(f"Facebook code exchange failed: {resp.text}")
            data = resp.json()
            return OAuthTokens(
                access_token=data["access_token"],
                expires_in=data.get("expires_in"),
            )

    async def refresh_token(self, refresh_token: str) -> OAuthTokens:
        # Facebook long-lived tokens don't refresh — re-authorize required
        raise SocialTokenError("Facebook tokens cannot be refreshed. Re-authorize.")

    async def post(self, tokens: OAuthTokens, content: PostContent) -> PostResult:
        if content.post_type == PostType.STORY:
            raise SocialPostError("Facebook Stories require Instagram connector")

        # Get page access token from long-lived user token
        page_token = await self._get_page_token(tokens.access_token)
        if not page_token:
            raise SocialAuthError("No Facebook Page connected")

        async with httpx.AsyncClient() as client:
            if content.media:
                # Upload and attach media
                post_data = await self._upload_media(client, page_token, content)
            else:
                post_data = {"message": content.text or ""}

            resp = await client.post(
                f"{GRAPH_API}/me/feed",
                params={"access_token": page_token},
                data=post_data,
            )
            if resp.status_code != 200:
                raise SocialPostError(f"Facebook post failed: {resp.text}")
            data = resp.json()
            return PostResult(platform_post_id=data["id"])

    async def _get_page_token(self, user_token: str) -> str | None:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{GRAPH_API}/me/accounts",
                params={"access_token": user_token},
            )
            if resp.status_code == 200:
                pages = resp.json().get("data", [])
                if pages:
                    return pages[0]["access_token"]
        return None

    async def _upload_media(self, client: httpx.AsyncClient, page_token: str, content: PostContent) -> dict:
        # For video, upload as unpublished then attach
        # For image, use direct URL
        msg = {"message": content.text or ""}
        if content.media and content.media[0].type.value == "image":
            msg["link"] = content.media[0].url
        elif content.media and content.media[0].type.value == "video":
            resp = await client.post(
                f"{GRAPH_API}/me/videos",
                params={"access_token": page_token},
                data={"file_url": content.media[0].url, "published": "false"},
            )
            if resp.status_code == 200:
                msg["attached_media[0]"] = {"media_fbid": resp.json()["id"]}
        return msg


register_connector(FacebookGraphConnector())
