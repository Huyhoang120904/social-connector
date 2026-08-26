import hashlib

import jwt
import pytest

from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def test_password_roundtrip():
    hashed = hash_password("s3cret-password")
    assert hashed != "s3cret-password"
    assert verify_password("s3cret-password", hashed) is True
    assert verify_password("wrong", hashed) is False


def test_access_token_payload():
    token = create_access_token("abc-123", "admin")
    payload = decode_access_token(token)
    assert payload["sub"] == "abc-123"
    assert payload["role"] == "admin"
    assert payload["type"] == "access"


def test_garbage_token_rejected():
    with pytest.raises(jwt.PyJWTError):
        decode_access_token("not-a-jwt")


def test_refresh_token_pair():
    raw1, h1 = generate_refresh_token()
    raw2, h2 = generate_refresh_token()
    assert raw1 != raw2
    assert h1 == hash_refresh_token(raw1)
    assert len(h1) == 64
    assert h1 == hashlib.sha256(raw1.encode()).hexdigest()
