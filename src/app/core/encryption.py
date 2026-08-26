from cryptography.fernet import Fernet

from app.core.config import settings
from app.core.exceptions import EncryptionError

_fernet: Fernet | None = None


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        if not settings.fernet_key:
            raise EncryptionError("FERNET_KEY not configured")
        _fernet = Fernet(settings.fernet_key.encode())
    return _fernet


def encrypt_token(plaintext: str) -> str:
    """Encrypt a token string for storage."""
    try:
        return _get_fernet().encrypt(plaintext.encode()).decode()
    except Exception as err:
        raise EncryptionError("Failed to encrypt token") from err


def decrypt_token(ciphertext: str) -> str:
    """Decrypt a stored token."""
    try:
        return _get_fernet().decrypt(ciphertext.encode()).decode()
    except Exception as err:
        raise EncryptionError("Failed to decrypt token") from err
