# Social Media Connector Design

## Overview

Pluggable social media connector for OAuth authentication and posting across Facebook, Instagram, and TikTok. Users login once, tokens persist in DB, posts can be made anytime.

## Goals

- OAuth2 redirect flow for Facebook, Instagram, TikTok
- Store access/refresh tokens per connected account
- Post text + images + videos as Post/Story/Reel
- Pluggable: add new platform = 1 file, no changes to core

## Architecture

### Pluggable Pattern: Strategy + Registry

Abstract base class defines the contract. Platform implementations self-register. Registry maps platform name → connector instance.

```
_sdk/social/base.py          — SocialConnector ABC
_sdk/social/schemas.py       — PostContent, MediaItem, OAuthTokens, PostResult
_sdk/social/__init__.py      — registry, get_connector(), register_connector()
integrations/social_connector/facebook.py   — Facebook Graph API
integrations/social_connector/instagram.py  — Instagram Graph API (via Facebook Business)
integrations/social_connector/tiktok.py     — TikTok Content Posting API
```

### Data Model

```sql
CREATE TABLE social_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    platform VARCHAR(50) NOT NULL,          -- "facebook" | "instagram" | "tiktok"
    platform_user_id VARCHAR(255) NOT NULL,
    access_token TEXT NOT NULL,              -- encrypted at rest (Fernet)
    refresh_token TEXT,                      -- encrypted at rest (Fernet)
    token_expires_at TIMESTAMPTZ,
    extra JSONB,                            -- platform-specific metadata
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    UNIQUE(user_id, platform)
);
```

**Token encryption:** `access_token` and `refresh_token` encrypted via Fernet symmetric encryption. Key stored in `Settings.fernet_key` (env var). Encrypt on write, decrypt on read — transparent to service layer.

**`extra` field shape per platform:**

| Platform | extra contents |
|----------|---------------|
| Facebook | `{"page_id": "...", "page_name": "...", "scopes": ["pages_manage_posts"]}` |
| Instagram | `{"ig_user_id": "...", "facebook_page_id": "...", "business_account": true}` |
| TikTok | `{"open_id": "...", "scopes": ["video.publish"]}` |

**Upsert logic:** Match on `(user_id, platform)`. If row exists → update tokens + extra. If not → insert new row. This handles token refresh and reconnection cleanly.

### OAuth Flow

```
1. GET /api/v1/social/{platform}/auth
   - Require authenticated user (get_current_user)
   - Generate random state (secrets.token_urlsafe)
   - Store in Redis: "social_state:{state}" → {user_id, platform} (5min TTL)
   - Return { redirect_url: connector.get_auth_url(state) }

2. Frontend redirects user to platform OAuth consent screen

3. GET /api/v1/social/{platform}/callback?code=...&state=...
   - Validate state from Redis, delete immediately (single-use)
   - If state invalid → redirect to SOCIAL_AUTH_ERROR_URL?error=invalid_state
   - Exchange code for tokens via connector.exchange_code()
   - If exchange fails → redirect to SOCIAL_AUTH_ERROR_URL?error=exchange_failed
   - Upsert SocialAccount row (match on user_id + platform, update tokens)
   - Redirect to SOCIAL_AUTH_SUCCESS_URL?platform={platform}
```

### Posting

```
POST /api/v1/social/post
Body: { platform, account_id, content: { text, media[], post_type } }

Flow:
1. Load SocialAccount by id + platform
2. Get connector from registry
3. Check token expiry → refresh if needed
4. Call connector.post(tokens, content)
5. Return PostResult (platform_post_id, url, status)
```

### Content Schema

```python
class PostType(str, Enum):
    POST = "post"
    STORY = "story"
    REEL = "reel"

class MediaType(str, Enum):
    IMAGE = "image"
    VIDEO = "video"

class MediaItem(BaseModel):
    url: str                    # pre-uploaded or public URL
    type: MediaType

class PostContent(BaseModel):
    text: str | None = None
    media: list[MediaItem] | None = None
    post_type: PostType = PostType.POST
```

**Platform constraints** — enforced in `connector.post()`:

| Platform | Constraints |
|----------|------------|
| Facebook | text-only OK. Images/videos require page_id. Stories: images only. |
| Instagram | Media required. REEL: video only, max 90s. STORY: image or video, max 60s. Container-first workflow. |
| TikTok | Video required for POST. REEL: video only. STORY: image or video. |

### Connector Interface

```python
from typing import ClassVar

class OAuthTokens(BaseModel):
    access_token: str
    refresh_token: str | None = None
    expires_in: int | None = None        # seconds from now

class PostStatus(str, Enum):
    PUBLISHED = "published"
    PENDING = "pending"
    FAILED = "failed"

class PostResult(BaseModel):
    platform_post_id: str
    url: str | None = None
    status: PostStatus = PostStatus.PUBLISHED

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
        """Publish content to the platform. Validate platform constraints before posting."""
```

### Registry

```python
_registry: dict[str, SocialConnector] = {}

def register_connector(connector: SocialConnector) -> None:
    _registry[connector.platform] = connector

def get_connector(platform: str) -> SocialConnector:
    if platform not in _registry:
        raise ValueError(f"Unsupported platform: {platform}")
    return _registry[platform]
```

Platform files call `register_connector()` at import time. `__init__.py` imports all platform modules to trigger registration.

## File Structure

```
src/app/
├── _sdk/
│   ├── __init__.py
│   └── social/
│       ├── __init__.py           # imports all connectors, exposes get_connector
│       ├── base.py               # SocialConnector ABC
│       └── schemas.py            # OAuthTokens, PostContent, MediaItem, PostResult, PostType, PostStatus
├── integrations/
│   └── social_connector/
│       ├── __init__.py           # imports facebook, instagram, tiktok
│       ├── facebook.py           # Facebook Graph API connector
│       ├── instagram.py          # Instagram Graph API connector
│       └── tiktok.py             # TikTok Content Posting API connector
├── core/
│   ├── config.py                 # add social auth + fernet settings
│   ├── encryption.py             # Fernet encrypt/decrypt helpers
│   └── exceptions.py             # add social + encryption errors
├── models/
│   └── social_account.py         # SocialAccount SQLAlchemy model
├── schemas/
│   └── social.py                 # Pydantic request/response schemas
├── repositories/
│   └── social_account.py         # SocialAccountRepository
├── services/
│   └── social_service.py         # SocialService (OAuth flow + posting logic)
├── api/v1/social/
│   ├── __init__.py
│   ├── auth.py                   # GET /auth, GET /callback
│   └── post.py                   # POST /post
├── api/v1/router.py              # add social router
└── deps.py                       # add social service dependency
```

## Dependencies

```toml
# promote from dev to main
"httpx>=0.28"
```

## Config additions

```python
# Settings additions
social_auth_success_url: str = "http://localhost:3000/auth/success"
social_auth_error_url: str = "http://localhost:3000/auth/error"
fernet_key: str = ""  # Fernet symmetric key for token encryption (generate via Fernet.generate_key())

# Per-platform (via .env)
facebook_client_id: str = ""
facebook_client_secret: str = ""
instagram_client_id: str = ""         # optional: uses Facebook credentials if empty
instagram_client_secret: str = ""
tiktok_client_key: str = ""
tiktok_client_secret: str = ""
```

## Error Handling

- `SocialAuthError` — OAuth flow failures (bad state, code exchange failed)
- `SocialTokenError` — Token refresh/invalid
- `SocialPostError` — Post failed (API error, content validation)
- `EncryptionError` — Fernet encrypt/decrypt failure (bad key, corrupted data)

All raised from `core/exceptions.py`.

## Migration

Alembic migration for `social_accounts` table.

## Testing

- Unit: connector.post() with mocked httpx responses
- Unit: social_service OAuth flow with mocked connector + Redis
- Unit: encryption helpers (encrypt/decrypt roundtrip)
- Integration: callback endpoint with mocked token exchange
- SQLite-compatible (JSONB → JSON for tests)

## Platform Notes

| Platform | OAuth Flow | Post API | Notes |
|----------|-----------|----------|-------|
| Facebook | OAuth 2.0 | Graph API /me/feed | Needs pages_read_engagement, pages_manage_posts scopes |
| Instagram | OAuth 2.0 (via Facebook) | Graph API /{ig-user-id}/media | Business/Creator account required. Image/video must be published via container first. |
| TikTok | OAuth 2.0 | /v2/post/publish/ | Video only for regular posts. Stories/Reels use different endpoints. |
