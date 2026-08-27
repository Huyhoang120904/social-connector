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
