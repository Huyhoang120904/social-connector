from app.core.config import get_settings


def test_settings_defaults():
    s = get_settings()
    assert s.jwt_algorithm == "HS256"
    assert s.access_token_expire_minutes == 30
    assert s.refresh_token_expire_days == 14


def test_settings_cached():
    assert get_settings() is get_settings()


def test_settings_social_defaults():
    s = get_settings()
    assert s.social_auth_success_url == "http://localhost:3000/auth/success"
    assert s.social_auth_error_url == "http://localhost:3000/auth/error"
    assert s.fernet_key == ""
    assert s.facebook_client_id == ""
    assert s.facebook_client_secret == ""
    assert s.instagram_client_id == ""
    assert s.instagram_client_secret == ""
    assert s.tiktok_client_key == ""
    assert s.tiktok_client_secret == ""
