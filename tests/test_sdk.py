import pytest

from app._sdk.social import (
    MediaItem,
    MediaType,
    OAuthTokens,
    PostContent,
    PostResult,
    PostStatus,
    PostType,
    SocialConnector,
    _registry,
    get_connector,
    register_connector,
)


@pytest.fixture(autouse=True)
def _clean_registry():
    """Ensure registry is clean between tests."""
    _registry.clear()
    yield
    _registry.clear()


def test_schemas_roundtrip():
    tokens = OAuthTokens(access_token="tok", refresh_token="ref", expires_in=3600)
    assert tokens.access_token == "tok"
    assert tokens.refresh_token == "ref"
    assert tokens.expires_in == 3600


def test_schemas_defaults():
    content = PostContent(text="hello")
    assert content.post_type == PostType.POST
    assert content.media is None


def test_post_content_optional_text():
    content = PostContent(media=[MediaItem(url="http://x", type=MediaType.IMAGE)])
    assert content.text is None
    assert len(content.media) == 1


def test_post_result_defaults():
    result = PostResult(platform_post_id="123")
    assert result.status == PostStatus.PUBLISHED
    assert result.url is None


def test_enums():
    assert PostType.POST == "post"
    assert PostType.STORY == "story"
    assert PostType.REEL == "reel"
    assert MediaType.IMAGE == "image"
    assert MediaType.VIDEO == "video"
    assert PostStatus.PUBLISHED == "published"
    assert PostStatus.PENDING == "pending"
    assert PostStatus.FAILED == "failed"


def test_invalid_enum_value():
    with pytest.raises(ValueError):
        PostType("invalid")


def test_connector_is_abstract():
    with pytest.raises(TypeError):
        SocialConnector()


def test_register_and_get():
    class FakeConnector(SocialConnector):
        platform = "test_platform"

        def get_auth_url(self, state):
            return ""

        async def exchange_code(self, code, redirect_uri):
            return OAuthTokens(access_token="x")

        async def refresh_token(self, refresh_token):
            return OAuthTokens(access_token="x")

        async def post(self, tokens, content):
            return PostResult(platform_post_id="1")

    conn = FakeConnector()
    register_connector(conn)
    assert get_connector("test_platform") is conn


def test_get_connector_unknown():
    with pytest.raises(ValueError, match="Unsupported platform"):
        get_connector("nonexistent")
