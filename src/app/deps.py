import uuid

import jwt
import redis.asyncio as aioredis
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.exceptions import AuthError, PermissionDeniedError
from app.core.redis import get_redis
from app.core.security import decode_access_token
from app.models.user import User, UserRole
from app.repositories.social_account import SocialAccountRepository
from app.repositories.user import UserRepository
from app.services.auth_service import AuthService
from app.services.social_service import SocialService
from app.services.user_service import UserService

_bearer = HTTPBearer(auto_error=False)


def get_user_repo(session: AsyncSession = Depends(get_db)) -> UserRepository:
    return UserRepository(session)


def get_user_service(repo: UserRepository = Depends(get_user_repo)) -> UserService:
    return UserService(repo)


def get_auth_service(
    users: UserService = Depends(get_user_service),
    redis: aioredis.Redis = Depends(get_redis),
) -> AuthService:
    return AuthService(users, redis)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    repo: UserRepository = Depends(get_user_repo),
) -> User:
    if credentials is None:
        raise AuthError("Not authenticated")
    try:
        payload = decode_access_token(credentials.credentials)
        if payload.get("type") != "access":
            raise AuthError("Invalid token type")
        user_id = uuid.UUID(payload["sub"])
    except jwt.PyJWTError as err:
        raise AuthError("Invalid or expired token") from err
    except (KeyError, ValueError) as err:
        raise AuthError("Invalid token payload") from err
    user = await repo.get(user_id)
    if user is None:
        raise AuthError("User no longer exists")
    if not user.is_active:
        raise AuthError("User is inactive")
    return user


def get_social_account_repo(
    session: AsyncSession = Depends(get_db),
) -> SocialAccountRepository:
    return SocialAccountRepository(session)


def get_social_service(
    repo: SocialAccountRepository = Depends(get_social_account_repo),
    redis: aioredis.Redis = Depends(get_redis),
) -> SocialService:
    return SocialService(repo, redis)


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise PermissionDeniedError("Admin privileges required")
    return current_user
