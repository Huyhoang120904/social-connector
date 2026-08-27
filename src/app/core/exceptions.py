from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DomainError(Exception):
    status_code = 500
    code = "domain_error"

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class NotFoundError(DomainError):
    status_code = 404
    code = "not_found"


class AlreadyExistsError(DomainError):
    status_code = 409
    code = "already_exists"


class AuthError(DomainError):
    status_code = 401
    code = "auth_error"


class PermissionDeniedError(DomainError):
    status_code = 403
    code = "permission_denied"


class SocialAuthError(DomainError):
    status_code = 400
    code = "social_auth_error"


class SocialTokenError(DomainError):
    status_code = 401
    code = "social_token_error"


class SocialPostError(DomainError):
    status_code = 502
    code = "social_post_error"


class EncryptionError(DomainError):
    status_code = 500
    code = "encryption_error"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )
