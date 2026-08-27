from fastapi import APIRouter, Depends

from app._sdk.social import MediaItem, PostContent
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
