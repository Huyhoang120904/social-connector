import uuid

from app.models.user import User
from app.repositories.user import UserRepository


async def test_create_and_get(session):
    repo = UserRepository(session)
    user = User(email="repo@b.co", hashed_password="h")
    created = await repo.create(user)
    assert created.id is not None
    fetched = await repo.get(created.id)
    assert fetched is not None
    assert fetched.email == "repo@b.co"
    assert await repo.get(uuid.uuid4()) is None


async def test_get_by_email(session):
    repo = UserRepository(session)
    await repo.create(User(email="find@b.co", hashed_password="h"))
    found = await repo.get_by_email("find@b.co")
    assert found is not None and found.email == "find@b.co"
    assert await repo.get_by_email("missing@b.co") is None


async def test_list_count_update_delete(session):
    repo = UserRepository(session)
    u1 = await repo.create(User(email="l1@b.co", hashed_password="h", full_name="One"))
    await repo.create(User(email="l2@b.co", hashed_password="h"))
    users = await repo.list(offset=0, limit=10)
    assert len(users) == 2
    assert await repo.count() == 2

    await repo.update(u1, full_name="Renamed")
    refreshed = await repo.get(u1.id)
    assert refreshed.full_name == "Renamed"

    await repo.delete(u1)
    assert await repo.count() == 1
