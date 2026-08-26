import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from app.core.encryption import decrypt_token
from app.models.social_account import SocialAccount
from app.models.user import User
from app.repositories.social_account import SocialAccountRepository
from app.repositories.user import UserRepository


@pytest.fixture(autouse=True)
def _fernet_key():
    """Set FERNET_KEY for encryption tests."""
    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode()
    with patch("app.core.encryption.settings") as mock_settings:
        mock_settings.fernet_key = key
        import app.core.encryption as enc

        enc._fernet = None
        yield
        enc._fernet = None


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


async def test_social_account_upsert_create(session):
    user = User(email="u1@b.co", hashed_password="h")
    session.add(user)
    await session.flush()
    repo = SocialAccountRepository(session)
    expires = datetime(2026, 12, 1, tzinfo=timezone.utc)
    account = await repo.upsert_by_user_and_platform(
        user_id=user.id,
        platform="github",
        platform_user_id="gh1",
        access_token="tok1",
        refresh_token="ref1",
        token_expires_at=expires,
        extra={"scope": "read"},
    )
    assert account.id is not None
    assert account.platform == "github"
    # Tokens are encrypted
    assert account.access_token != "tok1"
    assert account.refresh_token != "ref1"
    assert decrypt_token(account.access_token) == "tok1"
    assert decrypt_token(account.refresh_token) == "ref1"
    assert account.token_expires_at.replace(tzinfo=None) == expires.replace(tzinfo=None)
    assert account.extra == {"scope": "read"}


async def test_social_account_upsert_update(session):
    user = User(email="u2@b.co", hashed_password="h")
    session.add(user)
    await session.flush()
    repo = SocialAccountRepository(session)
    await repo.upsert_by_user_and_platform(
        user_id=user.id, platform="twitter", platform_user_id="t1", access_token="old"
    )
    updated = await repo.upsert_by_user_and_platform(
        user_id=user.id, platform="twitter", platform_user_id="t2", access_token="new"
    )
    assert updated.platform_user_id == "t2"
    assert decrypt_token(updated.access_token) == "new"
    assert await repo.count() == 1


async def test_social_account_get_by_user_and_platform(session):
    user = User(email="u3@b.co", hashed_password="h")
    session.add(user)
    await session.flush()
    repo = SocialAccountRepository(session)
    assert await repo.get_by_user_and_platform(user.id, "github") is None
    await repo.upsert_by_user_and_platform(
        user_id=user.id, platform="github", platform_user_id="g1", access_token="t"
    )
    found = await repo.get_by_user_and_platform(user.id, "github")
    assert found is not None and found.platform == "github"
