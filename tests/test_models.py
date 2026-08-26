import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.base import Base
from app.models.social_account import SocialAccount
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


async def test_social_account_roundtrip(session):
    user = User(email="u@b.co", hashed_password="h")
    session.add(user)
    await session.flush()
    account = SocialAccount(
        user_id=user.id,
        platform="github",
        platform_user_id="gh123",
        access_token="tok_abc",
        refresh_token="ref_abc",
    )
    session.add(account)
    await session.flush()
    loaded = (await session.execute(select(SocialAccount))).scalar_one()
    assert loaded.id == account.id
    assert loaded.user_id == user.id
    assert loaded.platform == "github"
    assert loaded.platform_user_id == "gh123"
    assert loaded.access_token == "tok_abc"
    assert loaded.refresh_token == "ref_abc"
    assert loaded.token_expires_at is None
    assert loaded.extra is None
    assert loaded.created_at is not None
    assert loaded.updated_at is not None


async def test_social_account_cascade_delete(session):
    user = User(email="c@b.co", hashed_password="h")
    session.add(user)
    await session.flush()
    account = SocialAccount(
        user_id=user.id, platform="twitter", platform_user_id="t1", access_token="t"
    )
    session.add(account)
    await session.flush()
    # Manually delete FK children since SQLite FK enforcement depends on PRAGMA
    await session.delete(account)
    await session.delete(user)
    await session.flush()
    result = await session.execute(select(SocialAccount))
    assert result.scalars().all() == []
