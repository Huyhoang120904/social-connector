import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.base import Base
from app.models.user import User, UserRole


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        yield s
    await engine.dispose()


async def test_user_roundtrip(session):
    user = User(email="a@b.co", hashed_password="h", role=UserRole.ADMIN)
    session.add(user)
    await session.flush()
    loaded = (await session.execute(select(User))).scalar_one()
    assert loaded.id == user.id
    assert isinstance(loaded.id, uuid.UUID)
    assert loaded.created_at is not None
    assert loaded.updated_at is not None
    assert created_by_is_none(loaded)
    assert loaded.role is UserRole.ADMIN
    assert loaded.is_active is True


def created_by_is_none(user: User) -> bool:
    return user.created_by is None and user.updated_by is None


async def test_duplicate_email_rejected(session):
    session.add(User(email="dup@b.co", hashed_password="h"))
    await session.flush()
    session.add(User(email="dup@b.co", hashed_password="h"))
    with pytest.raises(IntegrityError):
        await session.flush()
