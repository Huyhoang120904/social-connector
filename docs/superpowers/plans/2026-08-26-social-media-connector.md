# Social Media Connector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pluggable social media connector for OAuth authentication and posting across Facebook, Instagram, and TikTok.

**Architecture:** Strategy + Registry pattern. Abstract base class in `_sdk/social/` defines the contract. Platform implementations in `integrations/social_connector/` self-register. Service layer handles OAuth flow and token management. Tokens encrypted at rest via Fernet.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 async, Pydantic v2, httpx, redis, cryptography (Fernet)

**Spec:** `docs/superpowers/specs/2026-08-26-social-media-connector-design.md`

## Global Constraints

- Python >=3.12
- FastAPI >=0.115, SQLAlchemy >=2.0 (asyncio), Pydantic >=2.9
- httpx >=0.28 (promote from dev to main deps)
- cryptography >=43.0 (new dependency for Fernet)
- All new code follows existing layered architecture: router → service → repository
- Tokens encrypted at rest via Fernet symmetric encryption
- Tests use SQLite in-memory + fakeredis (no Docker needed)

## File Structure

```
src/app/
├── _sdk/
│   ├── __init__.py                    # empty (namespace package)
│   └── social/
│       ├── __init__.py                # registry + get_connector + import connectors
│       ├── base.py                    # SocialConnector ABC
│       └── schemas.py                 # OAuthTokens, PostContent, MediaItem, PostResult, PostStatus, PostType
├── integrations/
│   └── social_connector/
│       ├── __init__.py                # import facebook, instagram, tiktok
│       ├── facebook.py                # FacebookGraphConnector
│       ├── instagram.py               # InstagramGraphConnector
│       └── tiktok.py                  # TikTokConnector
├── core/
│   ├── config.py                      # add social + fernet settings
│   ├── encryption.py                  # encrypt_token, decrypt_token
│   └── exceptions.py                  # add SocialAuthError, SocialTokenError, SocialPostError, EncryptionError
├── models/
│   └── social_account.py              # SocialAccount model
├── schemas/
│   └── social.py                      # request/response Pydantic schemas
├── repositories/
│   └── social_account.py              # SocialAccountRepository
├── services/
│   └── social_service.py              # SocialService
├── api/v1/social/
│   ├── __init__.py                    # router = APIRouter()
│   ├── auth.py                        # GET /auth, GET /callback
│   └── post.py                        # POST /post
├── api/v1/router.py                   # add social_router
├── deps.py                            # add get_social_service
```

---

### Task 1: Core Infrastructure — Config, Exceptions, Encryption

**Files:**
- Modify: `src/app/core/config.py`
- Modify: `src/app/core/exceptions.py`
- Create: `src/app/core/encryption.py`
- Modify: `.env.example`

**Interfaces:**
- Consumes: existing `Settings` class, existing exception patterns
- Produces: `encrypt_token()`, `decrypt_token()`, new exception classes, config fields for social auth + fernet

- [ ] **Step 1: Add config fields**

Add to `src/app/core/config.py` `Settings` class:

```python
# Social Media OAuth
social_auth_success_url: str = "http://localhost:3000/auth/success"
social_auth_error_url: str = "http://localhost:3000/auth/error"
fernet_key: str = ""  # ponytail: dev default; set real key via .env in prod

# Facebook
facebook_client_id: str = ""
facebook_client_secret: str = ""

# Instagram
instagram_client_id: str = ""
instagram_client_secret: str = ""

# TikTok
tiktok_client_key: str = ""
tiktok_client_secret: str = ""
```

- [ ] **Step 2: Add exception classes**

Add to `src/app/core/exceptions.py`:

```python
class SocialAuthError(AppException):
    status_code = 400
    detail = "Social authentication failed"


class SocialTokenError(AppException):
    status_code = 401
    detail = "Social token invalid or expired"


class SocialPostError(AppException):
    status_code = 502
    detail = "Social post failed"


class EncryptionError(AppException):
    status_code = 500
    detail = "Encryption operation failed"
```

- [ ] **Step 3: Create encryption helpers**

Create `src/app/core/encryption.py`:

```python
from cryptography.fernet import Fernet

from app.core.config import settings
from app.core.exceptions import EncryptionError

_fernet: Fernet | None = None


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        if not settings.fernet_key:
            raise EncryptionError("FERNET_KEY not configured")
        _fernet = Fernet(settings.fernet_key.encode())
    return _fernet


def encrypt_token(plaintext: str) -> str:
    """Encrypt a token string for storage."""
    try:
        return _get_fernet().encrypt(plaintext.encode()).decode()
    except Exception as err:
        raise EncryptionError("Failed to encrypt token") from err


def decrypt_token(ciphertext: str) -> str:
    """Decrypt a stored token."""
    try:
        return _get_fernet().decrypt(ciphertext.encode()).decode()
    except Exception as err:
        raise EncryptionError("Failed to decrypt token") from err
```

- [ ] **Step 4: Update .env.example**

Add to `.env.example`:

```
# Social Media OAuth
SOCIAL_AUTH_SUCCESS_URL=http://localhost:3000/auth/success
SOCIAL_AUTH_ERROR_URL=http://localhost:3000/auth/error

# Fernet key — generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
FERNET_KEY=change-me

# Facebook
FACEBOOK_CLIENT_ID=
FACEBOOK_CLIENT_SECRET=

# Instagram (uses Facebook credentials if empty)
INSTAGRAM_CLIENT_ID=
INSTAGRAM_CLIENT_SECRET=

# TikTok
TIKTOK_CLIENT_KEY=
TIKTOK_CLIENT_SECRET=
```

- [ ] **Step 5: Add cryptography dependency**

Add to `pyproject.toml` `[project] dependencies`:

```toml
"cryptography>=43.0"
```

Add to `pyproject.toml` `[dependency-groups] dev` (keep httpx there too):

```toml
"httpx>=0.28"
```

Run: `uv sync`

- [ ] **Step 6: Commit**

```bash
git add src/app/core/config.py src/app/core/exceptions.py src/app/core/encryption.py .env.example pyproject.toml
git commit -m "feat: add core infrastructure for social media connector

- Config fields for OAuth + Fernet encryption
- Exception classes for social auth/token/post/encryption
- Encryption helpers (encrypt_token, decrypt_token)"
```

---

### Task 2: SDK Layer — Schemas, ABC, Registry

**Files:**
- Create: `src/app/_sdk/__init__.py`
- Create: `src/app/_sdk/social/__init__.py`
- Create: `src/app/_sdk/social/schemas.py`
- Create: `src/app/_sdk/social/base.py`

**Interfaces:**
- Consumes: nothing (pure interface layer)
- Produces: `SocialConnector` ABC, `get_connector()`, `register_connector()`, `OAuthTokens`, `PostContent`, `PostResult`, `PostStatus`, `PostType`, `MediaItem`, `MediaType`

- [ ] **Step 1: Create _sdk namespace package**

Create `src/app/_sdk/__init__.py`:

```python
```

- [ ] **Step 2: Create schemas**

Create `src/app/_sdk/social/schemas.py`:

```python
import enum

from pydantic import BaseModel


class PostType(str, enum.Enum):
    POST = "post"
    STORY = "story"
    REEL = "reel"


class MediaType(str, enum.Enum):
    IMAGE = "image"
    VIDEO = "video"


class MediaItem(BaseModel):
    url: str
    type: MediaType


class PostContent(BaseModel):
    text: str | None = None
    media: list[MediaItem] | None = None
    post_type: PostType = PostType.POST


class OAuthTokens(BaseModel):
    access_token: str
    refresh_token: str | None = None
    expires_in: int | None = None


class PostStatus(str, enum.Enum):
    PUBLISHED = "published"
    PENDING = "pending"
    FAILED = "failed"


class PostResult(BaseModel):
    platform_post_id: str
    url: str | None = None
    status: PostStatus = PostStatus.PUBLISHED
```

- [ ] **Step 3: Create ABC**

Create `src/app/_sdk/social/base.py`:

```python
from abc import ABC, abstractmethod
from typing import ClassVar

from app._sdk.social.schemas import OAuthTokens, PostContent, PostResult


class SocialConnector(ABC):
    platform: ClassVar[str]

    @abstractmethod
    def get_auth_url(self, state: str) -> str:
        """Return full OAuth authorization URL."""

    @abstractmethod
    async def exchange_code(self, code: str, redirect_uri: str) -> OAuthTokens:
        """Exchange authorization code for tokens."""

    @abstractmethod
    async def refresh_token(self, refresh_token: str) -> OAuthTokens:
        """Refresh an expired access token."""

    @abstractmethod
    async def post(self, tokens: OAuthTokens, content: PostContent) -> PostResult:
        """Publish content to the platform. Validate platform constraints."""
```

- [ ] **Step 4: Create registry**

Create `src/app/_sdk/social/__init__.py`:

```python
from app._sdk.social.base import SocialConnector
from app._sdk.social.schemas import (
    MediaItem,
    MediaType,
    OAuthTokens,
    PostContent,
    PostResult,
    PostStatus,
    PostType,
)

_registry: dict[str, SocialConnector] = {}


def register_connector(connector: SocialConnector) -> None:
    _registry[connector.platform] = connector


def get_connector(platform: str) -> SocialConnector:
    if platform not in _registry:
        raise ValueError(f"Unsupported platform: {platform}")
    return _registry[platform]


__all__ = [
    "SocialConnector",
    "get_connector",
    "register_connector",
    "OAuthTokens",
    "PostContent",
    "PostResult",
    "PostStatus",
    "PostType",
    "MediaItem",
    "MediaType",
]
```

- [ ] **Step 5: Commit**

```bash
git add src/app/_sdk/
git commit -m "feat: add SDK layer — SocialConnector ABC, schemas, registry

- OAuthTokens, PostContent, MediaItem, PostResult models
- SocialConnector abstract base class
- Platform registry (register_connector, get_connector)"
```

---

### Task 3: Database Layer — Model, Repository, Migration

**Files:**
- Create: `src/app/models/social_account.py`
- Modify: `src/app/models/__init__.py`
- Create: `src/app/repositories/social_account.py`
- Modify: `src/app/repositories/__init__.py`
- Create: `alembic/versions/<auto>_add_social_accounts.py`

**Interfaces:**
- Consumes: `app.models.base.BaseModel`, `app.repositories.base.GenericRepository`
- Produces: `SocialAccount` model, `SocialAccountRepository` with `upsert_by_user_and_platform()`

- [ ] **Step 1: Create SocialAccount model**

Create `src/app/models/social_account.py`:

```python
import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel


class SocialAccount(BaseModel):
    __tablename__ = "social_accounts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    platform: Mapped[str] = mapped_column(String(50), nullable=False)
    platform_user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    access_token: Mapped[str] = mapped_column(Text, nullable=False)  # encrypted
    refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)  # encrypted
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True)
```

- [ ] **Step 2: Update models __init__**

Add to `src/app/models/__init__.py`:

```python
from app.models.social_account import SocialAccount

__all__ = ["SocialAccount"]
```

- [ ] **Step 3: Create repository**

Create `src/app/repositories/social_account.py`:

```python
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.social_account import SocialAccount
from app.repositories.base import GenericRepository


class SocialAccountRepository(GenericRepository[SocialAccount]):
    def __init__(self, session: AsyncSession):
        super().__init__(SocialAccount, session)

    async def get_by_user_and_platform(
        self, user_id: uuid.UUID, platform: str
    ) -> SocialAccount | None:
        stmt = select(SocialAccount).where(
            SocialAccount.user_id == user_id,
            SocialAccount.platform == platform,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def upsert(
        self,
        user_id: uuid.UUID,
        platform: str,
        platform_user_id: str,
        access_token: str,
        refresh_token: str | None = None,
        token_expires_at: datetime | None = None,
        extra: dict | None = None,
    ) -> SocialAccount:
        existing = await self.get_by_user_and_platform(user_id, platform)
        if existing:
            existing.platform_user_id = platform_user_id
            existing.access_token = access_token
            existing.refresh_token = refresh_token
            existing.token_expires_at = token_expires_at
            if extra is not None:
                existing.extra = extra
            await self.session.flush()
            await self.session.refresh(existing)
            return existing
        account = SocialAccount(
            user_id=user_id,
            platform=platform,
            platform_user_id=platform_user_id,
            access_token=access_token,
            refresh_token=refresh_token,
            token_expires_at=token_expires_at,
            extra=extra,
        )
        return await self.create(account)
```

- [ ] **Step 4: Update repositories __init__**

Add to `src/app/repositories/__init__.py`:

```python
from app.repositories.social_account import SocialAccountRepository

__all__ = ["SocialAccountRepository"]
```

- [ ] **Step 5: Generate migration**

Run: `uv run alembic revision --autogenerate -m "add social_accounts table"`

- [ ] **Step 6: Verify migration**

Run: `uv run alembic upgrade head`

- [ ] **Step 7: Commit**

```bash
git add src/app/models/social_account.py src/app/models/__init__.py src/app/repositories/social_account.py src/app/repositories/__init__.py alembic/
git commit -m "feat: add SocialAccount model and repository

- SocialAccount model with encrypted token fields
- SocialAccountRepository with upsert_by_user_and_platform
- Alembic migration for social_accounts table"
```

---

### Task 4: Platform Connectors — Facebook, Instagram, TikTok

**Files:**
- Create: `src/app/integrations/__init__.py`
- Create: `src/app/integrations/social_connector/__init__.py`
- Create: `src/app/integrations/social_connector/facebook.py`
- Create: `src/app/integrations/social_connector/instagram.py`
- Create: `src/app/integrations/social_connector/tiktok.py`

**Interfaces:**
- Consumes: `app._sdk.social.SocialConnector`, `app._sdk.social.*` schemas, `app.core.config.settings`
- Produces: Three registered connectors: `FacebookGraphConnector`, `InstagramGraphConnector`, `TikTokConnector`

- [ ] **Step 1: Create integrations __init__**

Create `src/app/integrations/__init__.py`:

```python
```

- [ ] **Step 2: Create Facebook connector**

Create `src/app/integrations/social_connector/facebook.py`:

```python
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
```

- [ ] **Step 3: Create Instagram connector**

Create `src/app/integrations/social_connector/instagram.py`:

```python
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
```

- [ ] **Step 4: Create TikTok connector**

Create `src/app/integrations/social_connector/tiktok.py`:

```python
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
```

- [ ] **Step 5: Create connectors __init__**

Create `src/app/integrations/social_connector/__init__.py`:

```python
from app.integrations.social_connector.facebook import FacebookGraphConnector
from app.integrations.social_connector.instagram import InstagramGraphConnector
from app.integrations.social_connector.tiktok import TikTokConnector

__all__ = ["FacebookGraphConnector", "InstagramGraphConnector", "TikTokConnector"]
```

- [ ] **Step 6: Update SDK __init__ to import connectors**

Replace `src/app/_sdk/social/__init__.py` content:

```python
from app._sdk.social.base import SocialConnector
from app._sdk.social.schemas import (
    MediaItem,
    MediaType,
    OAuthTokens,
    PostContent,
    PostResult,
    PostStatus,
    PostType,
)

_registry: dict[str, SocialConnector] = {}


def register_connector(connector: SocialConnector) -> None:
    _registry[connector.platform] = connector


def get_connector(platform: str) -> SocialConnector:
    if platform not in _registry:
        raise ValueError(f"Unsupported platform: {platform}")
    return _registry[platform]


# Import connectors to trigger registration
from app.integrations.social_connector import (  # noqa: E402, F401
    FacebookGraphConnector,
    InstagramGraphConnector,
    TikTokConnector,
)

__all__ = [
    "SocialConnector",
    "get_connector",
    "register_connector",
    "OAuthTokens",
    "PostContent",
    "PostResult",
    "PostStatus",
    "PostType",
    "MediaItem",
    "MediaType",
]
```

- [ ] **Step 7: Commit**

```bash
git add src/app/integrations/ src/app/_sdk/social/__init__.py
git commit -m "feat: add Facebook, Instagram, TikTok connectors

- FacebookGraphConnector: OAuth + Graph API posting
- InstagramGraphConnector: OAuth + container-first publishing
- TikTokConnector: OAuth + video upload
- Self-registering via registry pattern"
```

---

### Task 5: Service Layer — SocialService

**Files:**
- Create: `src/app/services/social_service.py`
- Modify: `src/app/services/__init__.py`

**Interfaces:**
- Consumes: `SocialAccountRepository`, `get_connector()`, `decrypt_token`, `encrypt_token`, Redis
- Produces: `SocialService` with `initiate_auth()`, `handle_callback()`, `post()`

- [ ] **Step 1: Create SocialService**

Create `src/app/services/social_service.py`:

```python
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import redis.asyncio as aioredis

from app._sdk.social import get_connector, OAuthTokens, PostContent, PostResult
from app.core.config import settings
from app.core.encryption import decrypt_token, encrypt_token
from app.core.exceptions import SocialAuthError, SocialTokenError
from app.models.social_account import SocialAccount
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

        stored_user_id, stored_platform = raw.decode().split(":")
        if stored_platform != platform:
            raise SocialAuthError("State platform mismatch")

        connector = get_connector(platform)
        try:
            tokens = await connector.exchange_code(code, settings.social_auth_success_url)
        except Exception as err:
            raise SocialAuthError(f"Code exchange failed: {err}") from err

        user_id = uuid.UUID(stored_user_id)
        encrypted_access = encrypt_token(tokens.access_token)
        encrypted_refresh = encrypt_token(tokens.refresh_token) if tokens.refresh_token else None
        expires_at = None
        if tokens.expires_in:
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=tokens.expires_in)

        # Get platform_user_id from token (platform-specific)
        platform_user_id = await self._get_platform_user_id(platform, tokens)

        await self.repo.upsert(
            user_id=user_id,
            platform=platform,
            platform_user_id=platform_user_id,
            access_token=encrypted_access,
            refresh_token=encrypted_refresh,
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
        account = await self.repo.get_by_user_and_platform(user_id, platform)
        if account is None:
            raise SocialTokenError(f"No {platform} account connected")

        connector = get_connector(platform)
        tokens = OAuthTokens(
            access_token=decrypt_token(account.access_token),
            refresh_token=decrypt_token(account.refresh_token) if account.refresh_token else None,
        )

        # Refresh if expired
        if account.token_expires_at and account.token_expires_at < datetime.now(timezone.utc):
            if tokens.refresh_token:
                try:
                    new_tokens = await connector.refresh_token(tokens.refresh_token)
                    tokens.access_token = new_tokens.access_token
                    tokens.refresh_token = new_tokens.refresh_token or tokens.refresh_token
                    # Update stored tokens
                    account.access_token = encrypt_token(new_tokens.access_token)
                    if new_tokens.refresh_token:
                        account.refresh_token = encrypt_token(new_tokens.refresh_token)
                    await self.repo.session.flush()
                except Exception:
                    raise SocialTokenError("Token refresh failed. Re-authorize.")
            else:
                raise SocialTokenError("Token expired and no refresh token available")

        return await connector.post(tokens, content)

    async def _get_platform_user_id(self, platform: str, tokens: OAuthTokens) -> str:
        """Get platform-specific user ID from tokens."""
        # Platform-specific logic would go here
        # For now, use a placeholder that each connector could override
        import httpx

        if platform == "facebook":
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://graph.facebook.com/v19.0/me",
                    params={"access_token": tokens.access_token},
                )
                return resp.json().get("id", "unknown")
        elif platform == "instagram":
            # Instagram uses Facebook's OAuth, get via pages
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
```

- [ ] **Step 2: Update services __init__**

Add to `src/app/services/__init__.py`:

```python
from app.services.social_service import SocialService

__all__ = ["SocialService"]
```

- [ ] **Step 3: Commit**

```bash
git add src/app/services/social_service.py src/app/services/__init__.py
git commit -m "feat: add SocialService — OAuth flow, token management, posting

- initiate_auth: generate state + redirect URL
- handle_callback: validate state, exchange code, upsert
- post: load account, refresh if expired, post via connector"
```

---

### Task 6: API Layer — Schemas, Auth Endpoints, Post Endpoint

**Files:**
- Create: `src/app/schemas/social.py`
- Create: `src/app/api/v1/social/__init__.py`
- Create: `src/app/api/v1/social/auth.py`
- Create: `src/app/api/v1/social/post.py`
- Modify: `src/app/api/v1/router.py`

**Interfaces:**
- Consumes: `SocialService` from deps, request/response schemas
- Produces: `GET /api/v1/social/{platform}/auth`, `GET /api/v1/social/{platform}/callback`, `POST /api/v1/social/post`

- [ ] **Step 1: Create request/response schemas**

Create `src/app/schemas/social.py`:

```python
from pydantic import BaseModel

from app._sdk.social.schemas import MediaType, PostType


class AuthResponse(BaseModel):
    redirect_url: str


class CallbackResponse(BaseModel):
    platform: str
    status: str = "connected"


class PostRequest(BaseModel):
    platform: str
    text: str | None = None
    media_url: str | None = None
    media_type: MediaType | None = None
    post_type: PostType = PostType.POST


class PostResponse(BaseModel):
    platform_post_id: str
    url: str | None = None
    status: str


class ConnectedAccountResponse(BaseModel):
    id: str
    platform: str
    platform_user_id: str
    connected_at: str


class ListAccountsResponse(BaseModel):
    accounts: list[ConnectedAccountResponse]
```

- [ ] **Step 2: Create social router**

Create `src/app/api/v1/social/__init__.py`:

```python
from fastapi import APIRouter

router = APIRouter(prefix="/social", tags=["social"])
```

- [ ] **Step 3: Create auth endpoints**

Create `src/app/api/v1/social/auth.py`:

```python
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse

from app._sdk.social.schemas import OAuthTokens
from app.core.config import settings
from app.core.exceptions import SocialAuthError
from app.deps import get_current_user, get_social_service
from app.models.user import User
from app.schemas.social import AuthResponse, CallbackResponse
from app.services.social_service import SocialService

router = APIRouter()


@router.get("/{platform}/auth", response_model=AuthResponse)
async def initiate_auth(
    platform: str,
    user: User = Depends(get_current_user),
    service: SocialService = Depends(get_social_service),
):
    redirect_url = await service.initiate_auth(user.id, platform)
    return AuthResponse(redirect_url=redirect_url)


@router.get("/{platform}/callback")
async def handle_callback(
    platform: str,
    code: str = Query(...),
    state: str = Query(...),
    service: SocialService = Depends(get_social_service),
):
    try:
        await service.handle_callback(state, code, platform)
        return RedirectResponse(
            url=f"{settings.social_auth_success_url}?platform={platform}"
        )
    except SocialAuthError as err:
        return RedirectResponse(
            url=f"{settings.social_auth_error_url}?error={str(err)}"
        )
```

- [ ] **Step 4: Create post endpoint**

Create `src/app/api/v1/social/post.py`:

```python
from fastapi import APIRouter, Depends

from app._sdk.social import PostContent, MediaItem
from app.deps import get_current_user, get_social_service
from app.models.user import User
from app.schemas.social import PostRequest, PostResponse
from app.services.social_service import SocialService

router = APIRouter()


@router.post("/post", response_model=PostResponse)
async def create_post(
    body: PostRequest,
    user: User = Depends(get_current_user),
    service: SocialService = Depends(get_social_service),
):
    media = []
    if body.media_url and body.media_type:
        media.append(MediaItem(url=body.media_url, type=body.media_type))

    content = PostContent(
        text=body.text,
        media=media if media else None,
        post_type=body.post_type,
    )
    result = await service.post(user.id, body.platform, content)
    return PostResponse(
        platform_post_id=result.platform_post_id,
        url=result.url,
        status=result.status.value,
    )
```

- [ ] **Step 5: Mount social router**

Update `src/app/api/v1/router.py`:

```python
from fastapi import APIRouter

from app.api.v1.auth import auth
from app.api.v1.health import health
from app.api.v1.social import router as social_router
from app.api.v1.social import auth as social_auth, post as social_post
from app.api.v1.user import user

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(user.router, prefix="/user", tags=["user"])

# Social media connectors
social_router.include_router(social_auth.router)
social_router.include_router(social_post.router)
api_router.include_router(social_router)
```

- [ ] **Step 6: Commit**

```bash
git add src/app/schemas/social.py src/app/api/v1/social/ src/app/api/v1/router.py
git commit -m "feat: add social media API endpoints

- GET /social/{platform}/auth — initiate OAuth
- GET /social/{platform}/callback — handle OAuth callback
- POST /social/post — publish content"
```

---

### Task 7: Dependency Injection

**Files:**
- Modify: `src/app/deps.py`

**Interfaces:**
- Consumes: `SocialService`, `SocialAccountRepository`, Redis
- Produces: `get_social_service` dependency

- [ ] **Step 1: Add social service dependency**

Add to `src/app/deps.py`:

```python
from app.repositories.social_account import SocialAccountRepository
from app.services.social_service import SocialService


def get_social_account_repo(
    session: AsyncSession = Depends(get_db),
) -> SocialAccountRepository:
    return SocialAccountRepository(session)


def get_social_service(
    repo: SocialAccountRepository = Depends(get_social_account_repo),
    redis: aioredis.Redis = Depends(get_redis),
) -> SocialService:
    return SocialService(repo, redis)
```

- [ ] **Step 2: Commit**

```bash
git add src/app/deps.py
git commit -m "feat: add social service dependency injection"
```

---

### Task 8: Tests

**Files:**
- Create: `tests/test_encryption.py`
- Create: `tests/test_social_service.py`
- Create: `tests/test_social_connectors.py`

**Interfaces:**
- Consumes: all implemented modules
- Produces: passing test suite

- [ ] **Step 1: Write encryption tests**

Create `tests/test_encryption.py`:

```python
import os

import pytest

os.environ["FERNET_KEY"] = "test-key-for-testing-only-32-bytes!!"

from app.core.encryption import decrypt_token, encrypt_token
from app.core.exceptions import EncryptionError


def test_encrypt_decrypt_roundtrip():
    original = "my-secret-token-123"
    encrypted = encrypt_token(original)
    assert encrypted != original
    decrypted = decrypt_token(encrypted)
    assert decrypted == original


def test_different_inputs_produce_different_outputs():
    enc1 = encrypt_token("token-a")
    enc2 = encrypt_token("token-b")
    assert enc1 != enc2


def test_decrypt_wrong_key_raises():
    encrypted = encrypt_token("test")
    # Monkey-patch to use wrong key
    import app.core.encryption as enc_mod
    original_fernet = enc_mod._fernet
    enc_mod._fernet = None
    old_key = enc_mod.settings.fernet_key
    enc_mod.settings = type(enc_mod.settings)(
        fernet_key="wrong-key-wrong-key-wrong-key-wrong!"
    )
    try:
        with pytest.raises(EncryptionError):
            decrypt_token(encrypted)
    finally:
        enc_mod._fernet = original_fernet
        enc_mod.settings.fernet_key = old_key
```

- [ ] **Step 2: Write social service tests**

Create `tests/test_social_service.py`:

```python
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app._sdk.social import OAuthTokens, PostContent, PostResult, PostStatus, PostType
from app.core.exceptions import SocialAuthError, SocialTokenError
from app.services.social_service import SocialService, STATE_PREFIX


@pytest.fixture
def mock_redis():
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock()
    redis.delete = AsyncMock()
    return redis


@pytest.fixture
def mock_repo():
    repo = AsyncMock()
    repo.get_by_user_and_platform = AsyncMock(return_value=None)
    repo.upsert = AsyncMock()
    return repo


@pytest.fixture
def service(mock_repo, mock_redis):
    return SocialService(mock_repo, mock_redis)


@pytest.mark.asyncio
async def test_initiate_auth_generates_state(service, mock_redis):
    user_id = uuid.uuid4()
    with patch("app.services.social_service.get_connector") as mock_get:
        mock_connector = MagicMock()
        mock_connector.get_auth_url.return_value = "https://oauth.example.com/auth"
        mock_get.return_value = mock_connector

        url = await service.initiate_auth(user_id, "facebook")

        assert url == "https://oauth.example.com/auth"
        mock_redis.set.assert_called_once()
        call_args = mock_redis.set.call_args
        assert call_args[0][0].startswith(STATE_PREFIX)
        assert str(user_id) in call_args[0][1]


@pytest.mark.asyncio
async def test_handle_callback_invalid_state(service, mock_redis):
    mock_redis.get.return_value = None
    with pytest.raises(SocialAuthError, match="Invalid or expired state"):
        await service.handle_callback("bad-state", "code123", "facebook")


@pytest.mark.asyncio
async def test_handle_callback_success(service, mock_repo, mock_redis):
    user_id = uuid.uuid4()
    mock_redis.get.return_value = f"{user_id}:facebook".encode()

    with patch("app.services.social_service.get_connector") as mock_get:
        mock_connector = AsyncMock()
        mock_connector.exchange_code.return_value = OAuthTokens(
            access_token="new-token",
            refresh_token=None,
            expires_in=3600,
        )
        mock_connector.platform = "facebook"
        mock_get.return_value = mock_connector

        with patch("app.services.social_service.encrypt_token") as mock_enc:
            mock_enc.return_value = "encrypted-token"

            with patch.object(service, "_get_platform_user_id", return_value="fb-123"):
                result = await service.handle_callback("valid-state", "code123", "facebook")

                assert result == user_id
                mock_repo.upsert.assert_called_once()
```

- [ ] **Step 3: Write connector tests**

Create `tests/test_social_connectors.py`:

```python
import pytest

from app._sdk.social import PostContent, PostType
from app.core.exceptions import SocialPostError
from app.integrations.social_connector.facebook import FacebookGraphConnector
from app.integrations.social_connector.instagram import InstagramGraphConnector
from app.integrations.social_connector.tiktok import TikTokConnector


def test_facebook_platform():
    assert FacebookGraphConnector.platform == "facebook"


def test_instagram_platform():
    assert InstagramGraphConnector.platform == "instagram"


def test_tiktok_platform():
    assert TikTokConnector.platform == "tiktok"


def test_facebook_auth_url_contains_state():
    connector = FacebookGraphConnector()
    url = connector.get_auth_url("test-state")
    assert "state=test-state" in url
    assert "client_id=" in url


def test_instagram_auth_url_contains_state():
    connector = InstagramGraphConnector()
    url = connector.get_auth_url("test-state")
    assert "state=test-state" in url


def test_tiktok_auth_url_contains_state():
    connector = TikTokConnector()
    url = connector.get_auth_url("test-state")
    assert "state=test-state" in url


@pytest.mark.asyncio
async def test_tiktok_post_requires_video():
    connector = TikTokConnector()
    content = PostContent(text="hello", post_type=PostType.POST)
    with pytest.raises(SocialPostError, match="requires at least one media"):
        await connector.post(
            tokens=MagicMock(access_token="test"),
            content=content,
        )


@pytest.mark.asyncio
async def test_instagram_post_requires_media():
    connector = InstagramGraphConnector()
    content = PostContent(text="hello", post_type=PostType.POST)
    with pytest.raises(SocialPostError, match="requires at least one media"):
        await connector.post(
            tokens=MagicMock(access_token="test"),
            content=content,
        )
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/ -v`

Expected: All tests pass

- [ ] **Step 5: Commit**

```bash
git add tests/
git commit -m "test: add tests for encryption, social service, connectors

- Encryption roundtrip and error handling
- SocialService auth flow and callback
- Connector platform validation and constraints"
```

---

### Task 9: Final Integration and Verification

**Files:**
- Modify: `src/app/main.py` (if needed for lifespan)
- Verify: all files created, tests pass, migration works

**Interfaces:**
- Consumes: all previous tasks
- Produces: fully working social media connector

- [ ] **Step 1: Verify all imports resolve**

Run: `uv run python -c "from app._sdk.social import get_connector; print(get_connector('facebook'))"`

Expected: `<FacebookGraphConnector ...>`

- [ ] **Step 2: Verify full test suite**

Run: `uv run pytest tests/ -v --tb=short`

Expected: All tests pass

- [ ] **Step 3: Verify migration**

Run: `uv run alembic current`

Expected: Shows current migration

- [ ] **Step 4: Lint check**

Run: `uv run ruff check src/app/`

Expected: No errors

- [ ] **Step 5: Final commit**

```bash
git add -A
git commit -m "chore: verify social media connector integration

- All imports resolve
- Tests pass
- Migration applied
- Lint clean"
```

---

## Summary

| Task | What it delivers |
|------|-----------------|
| 1 | Config, exceptions, encryption helpers |
| 2 | SDK layer — ABC, schemas, registry |
| 3 | Database — model, repository, migration |
| 4 | Connectors — Facebook, Instagram, TikTok |
| 5 | Service — OAuth flow, token management, posting |
| 6 | API — auth endpoints, post endpoint |
| 7 | Dependency injection |
| 8 | Tests |
| 9 | Integration verification |
