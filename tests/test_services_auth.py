import pytest
from fakeredis.aioredis import FakeRedis

from app.core.exceptions import AuthError
from app.core.security import decode_access_token, hash_refresh_token
from app.models.user import UserRole
from app.repositories.user import UserRepository
from app.schemas.auth import LoginIn, RegisterIn
from app.services.auth_service import AuthService
from app.services.user_service import UserService


@pytest.fixture
async def redis():
    r = FakeRedis(decode_responses=True)
    yield r
    await r.aclose()


@pytest.fixture
def service(session, redis):
    return AuthService(UserService(UserRepository(session)), redis)


REG = RegisterIn(email="auth@b.co", password="longenough1")


async def test_first_user_is_admin_second_is_user(service):
    first = await service.register(REG)
    second = await service.register(RegisterIn(email="second@b.co", password="longenough1"))
    assert first.role is UserRole.ADMIN
    assert second.role is UserRole.USER


async def test_register_duplicate_raises(service):
    await service.register(REG)
    from app.core.exceptions import AlreadyExistsError

    with pytest.raises(AlreadyExistsError):
        await service.register(REG)


async def test_login_issues_pair_and_stores_hashed_refresh(service, redis):
    await service.register(REG)
    pair = await service.login(LoginIn(email="auth@b.co", password="longenough1"))
    payload = decode_access_token(pair.access_token)
    assert payload["type"] == "access"
    stored = await redis.get(f"refresh:{hash_refresh_token(pair.refresh_token)}")
    assert stored == str(payload["sub"])
    keys = await redis.keys("refresh:*")
    assert len(keys) == 1  # raw token never stored


async def test_login_wrong_password_raises(service):
    await service.register(REG)
    with pytest.raises(AuthError):
        await service.login(LoginIn(email="auth@b.co", password="wrongpassword"))


async def test_refresh_rotates_single_use(service, redis):
    await service.register(REG)
    old = await service.login(LoginIn(email="auth@b.co", password="longenough1"))

    new = await service.refresh(old.refresh_token)
    assert new.refresh_token != old.refresh_token
    assert await redis.get(f"refresh:{hash_refresh_token(old.refresh_token)}") is None
    reused = await redis.get(f"refresh:{hash_refresh_token(new.refresh_token)}")
    assert reused is not None

    with pytest.raises(AuthError):
        await service.refresh(old.refresh_token)  # replay blocked


async def test_logout_revokes(service, redis):
    await service.register(REG)
    pair = await service.login(LoginIn(email="auth@b.co", password="longenough1"))
    await service.logout(pair.refresh_token)
    assert await redis.keys("refresh:*") == []
    with pytest.raises(AuthError):
        await service.refresh(pair.refresh_token)
    await service.logout("never-existed")  # idempotent, no raise


async def test_inactive_user_cannot_login(session, redis):
    svc = AuthService(UserService(UserRepository(session)), redis)
    user = await svc.register(REG)
    user.is_active = False
    with pytest.raises(AuthError):
        await svc.login(LoginIn(email="auth@b.co", password="longenough1"))
