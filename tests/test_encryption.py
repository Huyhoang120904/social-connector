from unittest.mock import patch

import pytest

from app.core.config import get_settings
from app.core.encryption import decrypt_token, encrypt_token
from app.core.exceptions import EncryptionError


def test_settings_social_defaults():
    s = get_settings()
    assert s.social_auth_success_url == "http://localhost:3000/auth/success"
    assert s.social_auth_error_url == "http://localhost:3000/auth/error"
    assert s.fernet_key == ""
    assert s.facebook_client_id == ""
    assert s.tiktok_client_key == ""


def test_encrypt_decrypt_roundtrip():
    with patch("app.core.encryption.settings") as mock_settings:
        from cryptography.fernet import Fernet

        mock_settings.fernet_key = Fernet.generate_key().decode()
        # Reset cached fernet
        import app.core.encryption as enc

        enc._fernet = None

        token = "my-secret-oauth-token"
        encrypted = encrypt_token(token)
        assert encrypted != token
        assert decrypt_token(encrypted) == token

        enc._fernet = None


def test_encrypt_missing_key_raises():
    import app.core.encryption as enc

    enc._fernet = None
    with patch("app.core.encryption.settings") as mock_settings:
        mock_settings.fernet_key = ""
        with pytest.raises(EncryptionError, match="Failed to encrypt token"):
            encrypt_token("test")


def test_decrypt_bad_ciphertext_raises():
    import app.core.encryption as enc

    enc._fernet = None
    with patch("app.core.encryption.settings") as mock_settings:
        from cryptography.fernet import Fernet

        mock_settings.fernet_key = Fernet.generate_key().decode()
        enc._fernet = None
        with pytest.raises(EncryptionError, match="Failed to decrypt token"):
            decrypt_token("not-a-valid-token")
        enc._fernet = None
