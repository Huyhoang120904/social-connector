import uuid

from fastapi import APIRouter, Depends, Response, status

from app.core.exceptions import PermissionDeniedError
from app.deps import get_current_user, get_user_service, require_admin
from app.models.user import User, UserRole
from app.schemas.user import UserAdminCreate, UserRead, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserRead])
async def list_users(
    offset: int = 0,
    limit: int = 100,
    _: User = Depends(require_admin),
    service: UserService = Depends(get_user_service),
) -> list[User]:
    return list(await service.list(offset=max(offset, 0), limit=min(limit, 100)))


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserAdminCreate,
    admin: User = Depends(require_admin),
    service: UserService = Depends(get_user_service),
) -> User:
    return await service.create(data, actor_id=admin.id, role=data.role)


@router.get("/{user_id}", response_model=UserRead)
async def get_user(
    user_id: uuid.UUID,
    _: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
) -> User:
    return await service.get(user_id)


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: uuid.UUID,
    data: UserUpdate,
    current_user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
) -> User:
    if current_user.id != user_id and current_user.role != UserRole.ADMIN:
        raise PermissionDeniedError("You may only update your own profile")
    return await service.update(user_id, data, actor_id=current_user.id)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: uuid.UUID,
    _: User = Depends(require_admin),
    service: UserService = Depends(get_user_service),
) -> Response:
    await service.delete(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
