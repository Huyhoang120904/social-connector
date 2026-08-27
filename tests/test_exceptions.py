from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import (
    AlreadyExistsError,
    AuthError,
    EncryptionError,
    NotFoundError,
    PermissionDeniedError,
    SocialAuthError,
    SocialPostError,
    SocialTokenError,
    register_exception_handlers,
)


def build_app_with_route(exc: Exception) -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        raise exc

    return TestClient(app, raise_server_exceptions=False)


def test_not_found_shape():
    resp = build_app_with_route(NotFoundError("User not found")).get("/boom")
    assert resp.status_code == 404
    body = resp.json()
    assert body == {"detail": "User not found", "code": "not_found"}


def test_status_codes():
    cases = [
        (AlreadyExistsError("dup"), 409),
        (AuthError("nope"), 401),
        (PermissionDeniedError("forbidden"), 403),
        (SocialAuthError("failed"), 400),
        (SocialTokenError("expired"), 401),
        (SocialPostError("post failed"), 502),
        (EncryptionError("crypto bad"), 500),
    ]
    for exc, expected in cases:
        assert build_app_with_route(exc).get("/boom").status_code == expected
