from datetime import datetime, timedelta, timezone
from typing import ClassVar
from urllib.parse import urlencode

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


class InstagramGraphConnector(SocialConnector):
    platform: ClassVar[str] = "instagram"

    def get_auth_url(self, state: str) -> str:
        scopes = "instagram_basic,instagram_content_publish,pages_show_list,pages_read_engagement"
        return (
            f"https://www.facebook.com/v19.0/dialog/oauth"
            f"?client_id={settings.instagram_client_id or settings.facebook_client_id}"
            f"&redirect_uri={settings.social_auth_success_url}"
            f"&scope={scopes}"
            f"&state={state}"
        )

    async def exchange_code(self, code: str, redirect_uri: str) -> OAuthTokens:
        client_id = settings.instagram_client_id or settings.facebook_client_id
        client_secret = settings.instagram_client_secret or settings.facebook_client_secret
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{GRAPH_API}/oauth/access_token",
                params={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            if resp.status_code != 200:
                raise SocialAuthError(f"Instagram code exchange failed: {resp.text}")
            data = resp.json()
            return OAuthTokens(
                access_token=data["access_token"],
                expires_in=data.get("expires_in"),
            )

    async def refresh_token(self, refresh_token: str) -> OAuthTokens:
        raise SocialTokenError("Instagram tokens cannot be refreshed. Re-authorize.")

    async def post(self, tokens: OAuthTokens, content: PostContent) -> PostResult:
        if not content.media:
            raise SocialPostError("Instagram requires at least one media item")

        ig_user_id = await self._get_ig_user_id(tokens.access_token)
        if not ig_user_id:
            raise SocialAuthError("No Instagram Business account found")

        async with httpx.AsyncClient() as client:
            # Step 1: Create media container
            container_id = await self._create_container(client, ig_user_id, tokens.access_token, content)

            # Step 2: Publish container
            if content.post_type == PostType.REEL:
                resp = await client.post(
                    f"{GRAPH_API}/{ig_user_id}/media_publish",
                    params={"access_token": tokens.access_token},
                    data={"creation_id": container_id},
                )
            else:
                resp = await client.post(
                    f"{GRAPH_API}/{ig_user_id}/media_publish",
                    params={"access_token": tokens.access_token},
                    data={"creation_id": container_id},
                )

            if resp.status_code != 200:
                raise SocialPostError(f"Instagram publish failed: {resp.text}")
            data = resp.json()
            return PostResult(platform_post_id=data["id"])

    async def _get_ig_user_id(self, access_token: str) -> str | None:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{GRAPH_API}/me/accounts",
                params={"access_token": access_token},
            )
            if resp.status_code == 200:
                pages = resp.json().get("data", [])
                for page in pages:
                    ig_resp = await client.get(
                        f"{GRAPH_API}/{page['id']}?fields=instagram_business_account",
                        params={"access_token": access_token},
                    )
                    if ig_resp.status_code == 200:
                        ig_data = ig_resp.json().get("instagram_business_account")
                        if ig_data:
                            return ig_data["id"]
        return None

    async def _create_container(
        self, client: httpx.AsyncClient, ig_user_id: str, token: str, content: PostContent
    ) -> str:
        media = content.media[0]
        params = {"access_token": token}

        if media.type.value == "image":
            data = {"image_url": media.url}
            if content.text:
                data["caption"] = content.text
            resp = await client.post(
                f"{GRAPH_API}/{ig_user_id}/media", params=params, data=data
            )
        else:
            data = {"media_type": "REELS" if content.post_type == PostType.REEL else "STORIES"}
            data["video_url"] = media.url
            if content.text:
                data["caption"] = content.text
            resp = await client.post(
                f"{GRAPH_API}/{ig_user_id}/media", params=params, data=data
            )

        if resp.status_code != 200:
            raise SocialPostError(f"Instagram container creation failed: {resp.text}")
        return resp.json()["id"]


register_connector(InstagramGraphConnector())
