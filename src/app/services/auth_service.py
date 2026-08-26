import uuid

import redis.asyncio as aioredis

from app.core.config import settings
from app.core.exceptions import AuthError, NotFoundError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    verify_password,
)
from app.models.user import User, UserRole
from app.schemas.auth import LoginIn, RegisterIn, TokenPair
from app.services.user_service import UserService

REFRESH_PREFIX = "refresh:"


class AuthService:
    def __init__(self, users: UserService, redis: aioredis.Redis):
        self.users = users
        self.redis = redis

    async def register(self, data: RegisterIn) -> User:
        count = await self.users.repo.count()
        role = UserRole.ADMIN if count == 0 else UserRole.USER
        return await self.users.create(data, role=role)

    async def login(self, data: LoginIn) -> TokenPair:
        user = await self.users.get_by_email(data.email)
        if user is None:
            raise AuthError("Invalid email or password")
        if not verify_password(data.password, user.hashed_password):
            raise AuthError("Invalid email or password")
        self._ensure_active(user)
        return await self._issue_tokens(user)

    async def refresh(self, raw_token: str) -> TokenPair:
        key = REFRESH_PREFIX + hash_refresh_token(raw_token)
        stored_user_id = await self.redis.get(key)
        if stored_user_id is None:
            raise AuthError("Invalid or expired refresh token")
        await self.redis.delete(key)  # rotation: refresh token is single-use
        try:
            user = await self.users.get(uuid.UUID(stored_user_id))
        except (NotFoundError, ValueError):
            raise AuthError("Invalid or expired refresh token") from None
        self._ensure_active(user)
        return await self._issue_tokens(user)

    async def logout(self, raw_token: str) -> None:
        await self.redis.delete(REFRESH_PREFIX + hash_refresh_token(raw_token))

    @staticmethod
    def _ensure_active(user: User) -> None:
        if not user.is_active:
            raise AuthError("User is inactive")

    async def _issue_tokens(self, user: User) -> TokenPair:
        raw_refresh, hashed = generate_refresh_token()
        await self.redis.set(
            REFRESH_PREFIX + hashed,
            str(user.id),
            ex=settings.refresh_token_expire_days * 86400,
        )
        return TokenPair(
            access_token=create_access_token(str(user.id), user.role.value),
            refresh_token=raw_refresh,
        )
