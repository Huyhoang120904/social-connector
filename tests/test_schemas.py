import pytest
from pydantic import ValidationError

from app.models.user import UserRole
from app.schemas.auth import LoginIn, TokenPair
from app.schemas.user import UserAdminCreate, UserCreate, UserRead, UserUpdate


def test_user_create_valid():
    data = UserCreate(email="a@b.co", password="longenough1", full_name="A")
    assert data.email == "a@b.co"


def test_short_password_rejected():
    with pytest.raises(ValidationError):
        UserCreate(email="a@b.co", password="short")


def test_bad_email_rejected():
    with pytest.raises(ValidationError):
        UserCreate(email="not-an-email", password="longenough1")


def test_admin_create_default_role():
    data = UserAdminCreate(email="a@b.co", password="longenough1")
    assert data.role is UserRole.USER


def test_user_update_all_optional():
    assert UserUpdate().model_dump(exclude_unset=True) == {}


def test_login_and_tokens():
    login = LoginIn(email="a@b.co", password="x")
    pair = TokenPair(access_token="a", refresh_token="r")
    assert pair.token_type == "bearer"
    assert login.password == "x"


def test_user_read_from_attributes():
    class Obj:
        id = __import__("uuid").uuid4()
        email = "a@b.co"
        full_name = None
        is_active = True
        role = UserRole.USER
        created_at = __import__("datetime").datetime(2026, 1, 1)
        updated_at = __import__("datetime").datetime(2026, 1, 1)

    read = UserRead.model_validate(Obj())
    assert read.email == "a@b.co"
