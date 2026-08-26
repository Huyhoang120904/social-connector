from app.core.config import get_settings


def test_settings_defaults():
    s = get_settings()
    assert s.jwt_algorithm == "HS256"
    assert s.access_token_expire_minutes == 30
    assert s.refresh_token_expire_days == 14


def test_settings_cached():
    assert get_settings() is get_settings()
