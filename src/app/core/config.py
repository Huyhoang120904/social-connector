from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    # App
    app_name: str = "FastAPI Base"
    debug: bool = False

    # Database / Redis
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/app"
    redis_url: str = "redis://localhost:6379/0"

    # JWT
    jwt_secret_key: str = "change-me"  # ponytail: dev default; set real secret via .env in prod
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14

    # CORS
    cors_origins: list[str] = []

    # Social Media OAuth
    social_auth_success_url: str = "http://localhost:3000/auth/success"
    social_auth_error_url: str = "http://localhost:3000/auth/error"
    fernet_key: str = ""  # ponytail: dev default; set real key via .env in prod

    # Facebook
    facebook_client_id: str = ""
    facebook_client_secret: str = ""

    # Instagram
    instagram_client_id: str = ""
    instagram_client_secret: str = ""

    # TikTok
    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
