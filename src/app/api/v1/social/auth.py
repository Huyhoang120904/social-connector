from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse

from app.core.config import settings
from app.core.exceptions import DomainError, SocialAuthError
from app.deps import get_current_user, get_social_service
from app.models.user import User
from app.schemas.social import AuthResponse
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
    except DomainError as err:
        return RedirectResponse(
            url=f"{settings.social_auth_error_url}?error={str(err)}"
        )
