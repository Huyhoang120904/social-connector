import uuid
from collections.abc import Sequence

from app.core.exceptions import AlreadyExistsError, NotFoundError
from app.core.security import hash_password
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserUpdate


class UserService:
    def __init__(self, repo: UserRepository):
        self.repo = repo

    async def create(
        self,
        data: UserCreate,
        *,
        actor_id: uuid.UUID | None = None,
        role: UserRole = UserRole.USER,
    ) -> User:
        if await self.repo.get_by_email(data.email):
            raise AlreadyExistsError(f"User with email {data.email} already exists")
        user = User(
            email=data.email,
            hashed_password=hash_password(data.password),
            full_name=data.full_name,
            role=role,
            created_by=actor_id,
            updated_by=actor_id,
        )
        return await self.repo.create(user)

    async def get(self, user_id: uuid.UUID) -> User:
        user = await self.repo.get(user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user

    async def get_by_email(self, email: str) -> User | None:
        return await self.repo.get_by_email(email)

    async def list(self, offset: int = 0, limit: int = 100) -> Sequence[User]:
        return await self.repo.list(offset=offset, limit=limit)

    async def update(self, user_id: uuid.UUID, data: UserUpdate, *, actor_id: uuid.UUID) -> User:
        user = await self.get(user_id)
        fields = data.model_dump(exclude_unset=True)
        if fields.get("password"):
            fields["hashed_password"] = hash_password(fields.pop("password"))
        fields["updated_by"] = actor_id
        return await self.repo.update(user, **fields)

    async def delete(self, user_id: uuid.UUID) -> None:
        user = await self.get(user_id)
        await self.repo.delete(user)
