import enum

from pydantic import BaseModel


class PostType(enum.StrEnum):
    POST = "post"
    STORY = "story"
    REEL = "reel"


class MediaType(enum.StrEnum):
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


class PostStatus(enum.StrEnum):
    PUBLISHED = "published"
    PENDING = "pending"
    FAILED = "failed"


class PostResult(BaseModel):
    platform_post_id: str
    url: str | None = None
    status: PostStatus = PostStatus.PUBLISHED
