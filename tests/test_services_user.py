import json
import uuid

import pytest
from fakeredis.aioredis import FakeRedis

from app.core.exceptions import AlreadyExistsError, NotFoundError
from app.core.security import verify_password
from app.models.user import UserRole
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserUpdate
from app.services.cache import cache_delete, cache_get, cache_set
from app.services.user_service import UserService


@pytest.fixture
async def redis():
    r = FakeRedis(decode_responses=True)
    yield r
    await r.aclose()


async def test_cache_roundtrip(redis):
    await cache_set(redis, "k", {"a": 1}, ttl=60)
    assert await cache_get(redis, "k") == {"a": 1}
    ttl = await redis.ttl("k")
    assert 0 < ttl <= 60
    await cache_delete(redis, "k")
    assert await cache_get(redis, "k") is None


async def test_cache_uuid_serialized(redis):
    uid = uuid.uuid4()
    await cache_set(redis, "u", {"id": str(uid)})
    assert await cache_get(redis, "u") == {"id": str(uid)}
    assert isinstance(json.loads(await redis.get("u")), dict)


@pytest.fixture
def service(session):
    return UserService(UserRepository(session))


async def test_create_sets_role_and_audit(service, session):
    actor = uuid.uuid4()
    user = await service.create(
        UserCreate(email="svc@b.co", password="longenough1"),
        actor_id=actor,
        role=UserRole.ADMIN,
    )
    assert user.role is UserRole.ADMIN
    assert user.created_by == actor
    assert user.updated_by == actor
    assert verify_password("longenough1", user.hashed_password)


async def test_duplicate_email_raises(service):
    data = UserCreate(email="dup@b.co", password="longenough1")
    await service.create(data)
    with pytest.raises(AlreadyExistsError):
        await service.create(data)


async def test_get_missing_raises(service):
    with pytest.raises(NotFoundError):
        await service.get(uuid.uuid4())


async def test_update_hashes_password(service):
    user = await service.create(UserCreate(email="up@b.co", password="longenough1"))
    actor = uuid.uuid4()
    updated = await service.update(
        user.id, UserUpdate(password="newpassword1", full_name="New"), actor_id=actor
    )
    assert verify_password("newpassword1", updated.hashed_password)
    assert updated.full_name == "New"
    assert updated.updated_by == actor


async def test_delete(service):
    user = await service.create(UserCreate(email="del@b.co", password="longenough1"))
    await service.delete(user.id)
    with pytest.raises(NotFoundError):
        await service.get(user.id)
