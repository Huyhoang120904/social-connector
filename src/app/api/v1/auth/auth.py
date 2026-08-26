from fastapi import APIRouter, Depends, Response, status

from app.deps import get_auth_service, get_current_user
from app.models.user import User
from app.schemas.auth import LoginIn, RefreshIn, RegisterIn, TokenPair
from app.schemas.user import UserRead
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(
    data: RegisterIn,
    service: AuthService = Depends(get_auth_service),
) -> User:
    return await service.register(data)


@router.post("/login", response_model=TokenPair)
async def login(
    data: LoginIn,
    service: AuthService = Depends(get_auth_service),
) -> TokenPair:
    return await service.login(data)


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    data: RefreshIn,
    service: AuthService = Depends(get_auth_service),
) -> TokenPair:
    return await service.refresh(data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    data: RefreshIn,
    service: AuthService = Depends(get_auth_service),
) -> Response:
    await service.logout(data.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserRead)
async def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
