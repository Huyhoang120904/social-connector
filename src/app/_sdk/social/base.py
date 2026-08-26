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
