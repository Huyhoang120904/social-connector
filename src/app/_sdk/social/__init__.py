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
