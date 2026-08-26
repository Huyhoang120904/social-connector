# FastAPI Base Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Production-grade async FastAPI starter: PostgreSQL (SQLAlchemy 2.0 + Alembic) + Redis, JWT auth with refresh rotation, enum roles, layered router→service→repository.

**Architecture:** Layers live at app level (`models/`, `schemas/`, `repositories/`, `services/`); routers nest by domain under `api/v1/<domain>/`. Services receive repositories; repositories hold the `AsyncSession`; `get_db` commits per-request (unit of work per request — repos/services only `flush()`). Refresh tokens are opaque random strings stored SHA-256-hashed in Redis with TTL, rotated on every refresh.

**Tech Stack:** Python 3.12 · uv · FastAPI · SQLAlchemy 2.0 async (asyncpg) · Alembic · redis-py asyncio · pydantic-settings · pwdlib[bcrypt] · PyJWT · pytest + pytest-asyncio + httpx ASGI + aiosqlite + fakeredis · ruff

**Spec:** `docs/superpowers/specs/2026-08-26-fastapi-base-design.md`

## Global Constraints

- Python `>=3.12`; package manager is `uv` (`uv sync`, `uv run ...`) — never bare `pip`.
- Src layout: application package is `src/app/`. All imports are `from app...`.
- All tables plural snake_case (`users`). PKs are UUID4. Timestamps timezone-aware.
- Every model inherits `BaseModel` (= Base + `TimestampMixin` + `AuditMixin`) unless it must opt out with bare `Base`.
- Services raise domain exceptions from `app.core.exceptions`; routers never build error responses by hand.
- Repos and services call `flush()`, never `commit()` — commit happens in `get_db`.
- Refresh tokens: raw token returned once to client; only `sha256(raw)` stored under key `refresh:<hash>`.
- Tests run without Docker (aiosqlite + fakeredis via `dependency_overrides`). Docker Compose is for local dev + migration verification only.
- Ruff line length 100; lint must pass before every commit.
- First registered user becomes `admin`; all later self-registrations are `user`.
- Run tests as `uv run pytest -q` from repo root.

---

### Task 1: Project scaffold

**Files:**
- Create: `pyproject.toml`
- Create: `.gitignore`
- Create: `.env.example`
- Create: `docker-compose.yml`
- Create: `src/app/__init__.py`, `src/app/core/__init__.py`, `src/app/models/__init__.py`, `src/app/schemas/__init__.py`, `src/app/repositories/__init__.py`, `src/app/services/__init__.py`, `src/app/api/__init__.py`, `src/app/api/v1/__init__.py`, `tests/__init__.py`

**Interfaces:**
- Consumes: nothing.
- Produces: importable package `app`; dependency set used by every later task.

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[project]
name = "app"
version = "0.1.0"
description = "FastAPI base: PostgreSQL + Redis"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.32",
    "sqlalchemy[asyncio]>=2.0",
    "asyncpg>=0.30",
    "alembic>=1.14",
    "redis>=5.2",
    "pydantic-settings>=2.6",
    "pydantic[email]>=2.9",
    "pwdlib[bcrypt]>=0.2",
    "pyjwt>=2.10",
]

[dependency-groups]
dev = [
    "pytest>=8.3",
    "pytest-asyncio>=0.24",
    "httpx>=0.28",
    "aiosqlite>=0.20",
    "fakeredis>=2.26",
    "ruff>=0.8",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/app"]

[tool.ruff]
line-length = 100
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
testpaths = ["tests"]
```

- [ ] **Step 2: Write `.gitignore`**

```
__pycache__/
*.pyc
.venv/
.env
.pytest_cache/
.ruff_cache/
dist/
*.egg-info/
```

- [ ] **Step 3: Write `.env.example`**

```env
# App
APP_NAME="FastAPI Base"
DEBUG=false

# Database
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/app

# Redis
REDIS_URL=redis://localhost:6379/0

# JWT — generate with: uv run python -c "import secrets; print(secrets.token_urlsafe(64))"
JWT_SECRET_KEY=change-me
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=14

# CORS (comma-separated origins)
CORS_ORIGINS=[]
```

- [ ] **Step 4: Write `docker-compose.yml`**

```yaml
services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: app
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

volumes:
  pgdata:
```

- [ ] **Step 5: Create package directories**

Run:

```bash
mkdir -p src/app/core src/app/models src/app/schemas src/app/repositories src/app/services src/app/api/v1 tests
touch src/app/__init__.py src/app/core/__init__.py src/app/models/__init__.py \
  src/app/schemas/__init__.py src/app/repositories/__init__.py src/app/services/__init__.py \
  src/app/api/__init__.py src/app/api/v1/__init__.py tests/__init__.py
```

- [ ] **Step 6: Install dependencies**

Run: `uv sync`
Expected: lockfile created, no resolution errors.

- [ ] **Step 7: Verify import + tooling**

Run: `uv run python -c "import app; print('ok')"` → prints `ok`
Run: `uv run ruff check .` → `All checks passed!`

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml .gitignore .env.example docker-compose.yml uv.lock src tests
git commit -m "chore: scaffold project (uv, ruff, pytest, compose)"
```

---

### Task 2: Settings (`core/config.py`)

**Files:**
- Create: `src/app/core/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `settings: Settings` singleton and `get_settings() -> Settings` from `app.core.config`. Fields: `app_name`, `debug`, `database_url`, `redis_url`, `jwt_secret_key`, `jwt_algorithm`, `access_token_expire_minutes`, `refresh_token_expire_days`, `cors_origins: list[str]`.

- [ ] **Step 1: Write failing test**

```python
from app.core.config import get_settings


def test_settings_defaults():
    s = get_settings()
    assert s.jwt_algorithm == "HS256"
    assert s.access_token_expire_minutes == 30
    assert s.refresh_token_expire_days == 14


def test_settings_cached():
    assert get_settings() is get_settings()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.core.config'`

- [ ] **Step 3: Implement**

```python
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


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
```

Note: env var names map case-insensitively (`DATABASE_URL` → `database_url`); `CORS_ORIGINS` parses as JSON list.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_config.py -v`
Expected: 2 PASS

- [ ] **Step 5: Commit**

```bash
git add src/app/core/config.py tests/test_config.py
git commit -m "feat: pydantic-settings config"
```

---

### Task 3: Models — Base, mixins, User

**Files:**
- Create: `src/app/models/base.py`
- Create: `src/app/models/user.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `app.models.base`: `Base` (DeclarativeBase), `TimestampMixin` (`created_at`, `updated_at`), `AuditMixin` (`created_by`, `updated_by` nullable UUID FKs → `users.id`, ON DELETE SET NULL), `BaseModel` (abstract, applies both mixins).
  - `app.models.user`: `UserRole(str, Enum)` with values `"user"`/`"admin"`; `User` model, table `users`, fields `id: uuid.UUID`, `email`, `hashed_password`, `full_name`, `is_active`, `role`.

- [ ] **Step 1: Write failing test**

```python
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.base import Base
from app.models.user import User, UserRole


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        yield s
    await engine.dispose()


async def test_user_roundtrip(session):
    user = User(email="a@b.co", hashed_password="h", role=UserRole.ADMIN)
    session.add(user)
    await session.flush()
    loaded = (await session.execute(select(User))).scalar_one()
    assert loaded.id == user.id
    assert isinstance(loaded.id, uuid.UUID)
    assert loaded.created_at is not None
    assert loaded.updated_at is not None
    assert created_by_is_none(loaded)
    assert loaded.role is UserRole.ADMIN
    assert loaded.is_active is True


def created_by_is_none(user: User) -> bool:
    return user.created_by is None and user.updated_by is None


async def test_duplicate_email_rejected(session):
    session.add(User(email="dup@b.co", hashed_password="h"))
    await session.flush()
    session.add(User(email="dup@b.co", hashed_password="h"))
    with pytest.raises(IntegrityError):
        await session.flush()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.models.base'`

- [ ] **Step 3: Implement `src/app/models/base.py`**

```python
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Uuid, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class AuditMixin:
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class BaseModel(Base, TimestampMixin, AuditMixin):
    __abstract__ = True
```

- [ ] **Step 4: Implement `src/app/models/user.py`**

```python
import enum
import uuid

from sqlalchemy import Boolean, Enum, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel


class UserRole(str, enum.Enum):
    USER = "user"
    ADMIN = "admin"


class User(BaseModel):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    role: Mapped[UserRole] = mapped_column(
        # ponytail: non-native enum keeps sqlite tests + handwritten migration identical
        # to Postgres behavior; switch to native when a PG-only type is wanted.
        Enum(UserRole, name="user_role", native_enum=False),
        default=UserRole.USER,
        nullable=False,
    )
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_models.py -v`
Expected: 2 PASS

- [ ] **Step 6: Commit**

```bash
git add src/app/models tests/test_models.py
git commit -m "feat: declarative base, timestamp/audit mixins, User model"
```

---

### Task 4: DB + Redis providers (`core/db.py`, `core/redis.py`)

**Files:**
- Create: `src/app/core/db.py`
- Create: `src/app/core/redis.py`
- Test: `tests/test_providers.py`

**Interfaces:**
- Consumes: `settings` (Task 2).
- Produces:
  - `app.core.db`: `engine` (AsyncEngine), `SessionLocal` (async_sessionmaker), `get_db() -> AsyncGenerator[AsyncSession]` — yields session, commits on success, rolls back on exception.
  - `app.core.redis`: `redis_client` (Redis), `get_redis() -> AsyncGenerator[Redis]`.

- [ ] **Step 1: Write failing test**

```python
import pytest

from app.core.db import SessionLocal, get_db
from app.core.redis import get_redis


async def test_get_db_yields_then_closes():
    gen = get_db()
    session = await anext(gen)
    assert session is not None
    with pytest.raises(StopAsyncIteration):
        await anext(gen)  # clean exit => commit path ran


async def test_get_db_rolls_back_on_error():
    gen = get_db()
    session = await anext(gen)
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        with pytest.raises(RuntimeError):
            await gen.athrow(RuntimeError)


def test_sessionmaker_expire_on_commit_off():
    assert SessionLocal.kw["expire_on_commit"] is False


async def test_get_redis_yields_client():
    gen = get_redis()
    client = await anext(gen)
    assert client is not None
    with pytest.raises(StopAsyncIteration):
        await anext(gen)
```

Run: `uv run pytest tests/test_providers.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.core.db'`

- [ ] **Step 3: Implement `src/app/core/db.py`**

```python
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

engine = create_async_engine(settings.database_url, echo=settings.debug)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession]:
    """Unit of work per request: commit on success, rollback on any error."""
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

- [ ] **Step 4: Implement `src/app/core/redis.py`**

```python
from collections.abc import AsyncGenerator

import redis.asyncio as aioredis

from app.core.config import settings

redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)


async def get_redis() -> AsyncGenerator[aioredis.Redis]:
    yield redis_client
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_providers.py -v`
Expected: 4 PASS

- [ ] **Step 6: Lint + commit**

Run: `uv run ruff check .` — fix anything flagged.

```bash
git add src/app/core/db.py src/app/core/redis.py tests/test_providers.py
git commit -m "feat: db engine/session + redis client providers"
```

---

### Task 5: Security primitives (`core/security.py`)

**Files:**
- Create: `src/app/core/security.py`
- Test: `tests/test_security.py`

**Interfaces:**
- Consumes: `settings` (Task 2).
- Produces:
  - `hash_password(password: str) -> str`, `verify_password(password: str, hashed: str) -> bool`
  - `create_access_token(user_id: str, role: str) -> str` — payload `{sub, role, exp, type: "access"}`
  - `decode_access_token(token: str) -> dict` — raises `jwt.PyJWTError` subclasses on invalid/expired
  - `generate_refresh_token() -> tuple[str, str]` — returns `(raw_token, sha256_hex)`
  - `hash_refresh_token(raw: str) -> str` — lowercase sha256 hexdigest

- [ ] **Step 1: Write failing test**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_security.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.core.security'`

- [ ] **Step 3: Implement**

```python
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

_password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return _password_hasher.verify(password, hashed)


def create_access_token(user_id: str, role: str) -> str:
    expire = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": user_id,
        "role": role,
        "exp": expire,
        "type": "access",
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Raises jwt.PyJWTError subclass if signature invalid or token expired."""
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def generate_refresh_token() -> tuple[str, str]:
    """Returns (raw_token, sha256_hash). Only the hash ever touches storage."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_security.py -v`
Expected: 4 PASS

- [ ] **Step 5: Commit**

```bash
git add src/app/core/security.py tests/test_security.py
git commit -m "feat: password hashing + JWT access tokens + refresh token generation"
```

---

### Task 6: Domain exceptions + handlers (`core/exceptions.py`)

**Files:**
- Create: `src/app/core/exceptions.py`
- Test: `tests/test_exceptions.py`

**Interfaces:**
- Consumes: FastAPI.
- Produces:
  - Exception classes, each with `status_code` + `code` class attrs: `DomainError` (500, `domain_error`), `NotFoundError` (404, `not_found`), `AlreadyExistsError` (409, `already_exists`), `AuthError` (401, `auth_error`), `PermissionDeniedError` (403, `permission_denied`).
  - `register_exception_handlers(app: FastAPI) -> None` — maps `DomainError` → JSON `{"detail": message, "code": code}`.

- [ ] **Step 1: Write failing test**

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import (
    AlreadyExistsError,
    AuthError,
    NotFoundError,
    PermissionDeniedError,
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
    ]
    for exc, expected in cases:
        assert build_app_with_route(exc).get("/boom").status_code == expected
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_exceptions.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.core.exceptions'`

- [ ] **Step 3: Implement**

```python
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


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_exceptions.py -v`
Expected: 2 PASS

- [ ] **Step 5: Commit**

```bash
git add src/app/core/exceptions.py tests/test_exceptions.py
git commit -m "feat: domain exceptions + central handlers"
```

---

### Task 7: Generic + User repository

**Files:**
- Create: `src/app/repositories/base.py`
- Create: `src/app/repositories/user.py`
- Modify: `tests/conftest.py` (create — shared fixtures born here)
- Test: `tests/test_repositories.py`

**Interfaces:**
- Consumes: `Base`, `User` (Task 3); `AsyncSession`.
- Produces:
  - `GenericRepository(model: type[ModelT], session: AsyncSession)` generic over models bound to `Base`. Methods (all async): `get(entity_id: uuid.UUID) -> ModelT | None`, `get_by(**filters) -> ModelT | None`, `list(offset: int = 0, limit: int = 100) -> Sequence[ModelT]`, `count() -> int`, `create(entity) -> ModelT`, `update(entity, **fields) -> ModelT`, `delete(entity) -> None`. All mutations `flush()` only — never commit.
  - `UserRepository(session: AsyncSession)` — binds `User`; adds `get_by_email(email: str) -> User | None`.

- [ ] **Step 1: Write shared conftest (engine/session fixtures)**

Create `tests/conftest.py`:

```python
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.base import Base


@pytest.fixture
async def engine():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session_maker(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
async def session(session_maker):
    async with session_maker() as s:
        yield s
```

- [ ] **Step 2: Write failing test**

```python
import uuid

from app.models.user import User
from app.repositories.user import UserRepository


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
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/test_repositories.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.repositories'`

- [ ] **Step 4: Implement `src/app/repositories/base.py`**

```python
import uuid
from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class GenericRepository(Generic[ModelT]):
    """CRUD over one model. flush() only — commit belongs to the get_db dependency."""

    def __init__(self, model: type[ModelT], session: AsyncSession):
        self.model = model
        self.session = session

    async def get(self, entity_id: uuid.UUID) -> ModelT | None:
        return await self.session.get(self.model, entity_id)

    async def get_by(self, **filters: Any) -> ModelT | None:
        stmt = select(self.model).filter_by(**filters)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list(self, offset: int = 0, limit: int = 100) -> Sequence[ModelT]:
        stmt = select(self.model).offset(offset).limit(limit).order_by(self.model.created_at)
        return (await self.session.execute(stmt)).scalars().all()

    async def count(self) -> int:
        return (await self.session.execute(select(func.count()).select_from(self.model))).scalar_one()

    async def create(self, entity: ModelT) -> ModelT:
        self.session.add(entity)
        await self.session.flush()
        await self.session.refresh(entity)
        return entity

    async def update(self, entity: ModelT, **fields: Any) -> ModelT:
        for key, value in fields.items():
            setattr(entity, key, value)
        await self.session.flush()
        await self.session.refresh(entity)
        return entity

    async def delete(self, entity: ModelT) -> None:
        await self.session.delete(entity)
        await self.session.flush()
```

- [ ] **Step 5: Implement `src/app/repositories/user.py`**

```python
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.base import GenericRepository


class UserRepository(GenericRepository[User]):
    def __init__(self, session: AsyncSession):
        super().__init__(User, session)

    async def get_by_email(self, email: str) -> User | None:
        return await self.get_by(email=email)
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `uv run pytest tests/test_repositories.py -v`
Expected: 3 PASS

- [ ] **Step 7: Commit**

```bash
git add src/app/repositories tests/conftest.py tests/test_repositories.py
git commit -m "feat: generic repository + UserRepository"
```

---

### Task 8: Schemas (user + auth)

**Files:**
- Create: `src/app/schemas/user.py`
- Create: `src/app/schemas/auth.py`
- Test: `tests/test_schemas.py`

**Interfaces:**
- Consumes: `UserRole` (Task 3).
- Produces:
  - `app.schemas.user`: `UserBase` (`email: EmailStr`, `full_name: str | None`), `UserCreate(UserBase)` (+`password: str` min_length 8), `UserAdminCreate(UserCreate)` (+`role: UserRole = USER`), `UserUpdate` (`full_name: str | None`, `password: str | None`, both optional), `UserRead(UserBase)` (+`id`, `is_active`, `role`, `created_at`, `updated_at`; `from_attributes=True`).
  - `app.schemas.auth`: `LoginIn` (`email`, `password`), `RegisterIn(UserCreate)`, `TokenPair` (`access_token`, `refresh_token`, `token_type="bearer"`), `RefreshIn` (`refresh_token`).

- [ ] **Step 1: Write failing test**

```python
import pytest
from pydantic import ValidationError

from app.models.user import UserRole
from app.schemas.auth import LoginIn, TokenPair
from app.schemas.user import UserAdminCreate, UserCreate, UserRead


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_schemas.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.schemas.user'`

- [ ] **Step 3: Implement `src/app/schemas/user.py`**

```python
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.user import UserRole


class UserBase(BaseModel):
    email: EmailStr
    full_name: str | None = None


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserAdminCreate(UserCreate):
    role: UserRole = UserRole.USER


class UserUpdate(BaseModel):
    full_name: str | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserRead(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    is_active: bool
    role: UserRole
    created_at: datetime
    updated_at: datetime
```

- [ ] **Step 4: Implement `src/app/schemas/auth.py`**

```python
from pydantic import BaseModel, EmailStr

from app.schemas.user import UserCreate


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RegisterIn(UserCreate):
    pass


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshIn(BaseModel):
    refresh_token: str
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_schemas.py -v`
Expected: 7 PASS

- [ ] **Step 6: Commit**

```bash
git add src/app/schemas tests/test_schemas.py
git commit -m "feat: user/auth pydantic schemas"
```

---

### Task 9: Cache helpers + UserService

**Files:**
- Create: `src/app/services/cache.py`
- Create: `src/app/services/user_service.py`
- Test: `tests/test_services_user.py`

**Interfaces:**
- Consumes: `UserRepository` (Task 7), `User`/`UserRole` (Task 3), `hash_password` (Task 5), `NotFoundError`/`AlreadyExistsError` (Task 6), fakeredis.
- Produces:
  - `app.services.cache`: `cache_get(redis, key: str) -> Any | None`, `cache_set(redis, key: str, value: Any, ttl: int = 300) -> None`, `cache_delete(redis, *keys: str) -> None`. Values JSON-serialized.
  - `UserService(repo: UserRepository)` with methods:
    - `create(data: UserCreate, *, actor_id: uuid.UUID | None = None, role: UserRole = UserRole.USER) -> User` — raises `AlreadyExistsError` on duplicate email.
    - `get(user_id: uuid.UUID) -> User` — raises `NotFoundError`.
    - `get_by_email(email: str) -> User | None`
    - `list(offset: int = 0, limit: int = 100) -> Sequence[User]`
    - `update(user_id: uuid.UUID, data: UserUpdate, *, actor_id: uuid.UUID) -> User` — re-hashes `password` into `hashed_password`; stamps `updated_by`.
    - `delete(user_id: uuid.UUID) -> None` — raises `NotFoundError`.

- [ ] **Step 1: Write failing test**

```python
import json
import uuid

import pytest
from fakeredis.aioredis import FakeRedis

from app.core.exceptions import AlreadyExistsError, NotFoundError
from app.core.security import verify_password
from app.models.user import UserRole
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserUpdate
from app.services.cache import cache_delete, cache_get, cache_set
from app.services.user_service import UserService


@pytest.fixture
async def redis():
    r = FakeRedis(decode_responses=True)
    yield r
    await r.aclose()


async def test_cache_roundtrip(redis):
    await cache_set(redis, "k", {"a": 1}, ttl=60)
    assert await cache_get(redis, "k") == {"a": 1}
    ttl = await redis.ttl("k")
    assert 0 < ttl <= 60
    await cache_delete(redis, "k")
    assert await cache_get(redis, "k") is None


async def test_cache_uuid_serialized(redis):
    uid = uuid.uuid4()
    await cache_set(redis, "u", {"id": str(uid)})
    assert await cache_get(redis, "u") == {"id": str(uid)}
    assert isinstance(json.loads(await redis.get("u")), dict)


@pytest.fixture
def service(session):
    return UserService(UserRepository(session))


async def test_create_sets_role_and_audit(service, session):
    actor = uuid.uuid4()
    user = await service.create(
        UserCreate(email="svc@b.co", password="longenough1"),
        actor_id=actor,
        role=UserRole.ADMIN,
    )
    assert user.role is UserRole.ADMIN
    assert user.created_by == actor
    assert user.updated_by == actor
    assert verify_password("longenough1", user.hashed_password)


async def test_duplicate_email_raises(service):
    data = UserCreate(email="dup@b.co", password="longenough1")
    await service.create(data)
    with pytest.raises(AlreadyExistsError):
        await service.create(data)


async def test_get_missing_raises(service):
    with pytest.raises(NotFoundError):
        await service.get(uuid.uuid4())


async def test_update_hashes_password(service):
    user = await service.create(UserCreate(email="up@b.co", password="longenough1"))
    actor = uuid.uuid4()
    updated = await service.update(
        user.id, UserUpdate(password="newpassword1", full_name="New"), actor_id=actor
    )
    assert verify_password("newpassword1", updated.hashed_password)
    assert updated.full_name == "New"
    assert updated.updated_by == actor


async def test_delete(service):
    user = await service.create(UserCreate(email="del@b.co", password="longenough1"))
    await service.delete(user.id)
    with pytest.raises(NotFoundError):
        await service.get(user.id)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_services_user.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.cache'`

- [ ] **Step 3: Implement `src/app/services/cache.py`**

```python
import json
from typing import Any

import redis.asyncio as aioredis


async def cache_get(redis: aioredis.Redis, key: str) -> Any | None:
    raw = await redis.get(key)
    return json.loads(raw) if raw is not None else None


async def cache_set(redis: aioredis.Redis, key: str, value: Any, ttl: int = 300) -> None:
    await redis.set(key, json.dumps(value, default=str), ex=ttl)


async def cache_delete(redis: aioredis.Redis, *keys: str) -> None:
    if keys:
        await redis.delete(*keys)
```

- [ ] **Step 4: Implement `src/app/services/user_service.py`**

```python
import uuid
from collections.abc import Sequence

from app.core.exceptions import AlreadyExistsError, NotFoundError
from app.core.security import hash_password
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserUpdate


class UserService:
    def __init__(self, repo: UserRepository):
        self.repo = repo

    async def create(
        self,
        data: UserCreate,
        *,
        actor_id: uuid.UUID | None = None,
        role: UserRole = UserRole.USER,
    ) -> User:
        if await self.repo.get_by_email(data.email):
            raise AlreadyExistsError(f"User with email {data.email} already exists")
        user = User(
            email=data.email,
            hashed_password=hash_password(data.password),
            full_name=data.full_name,
            role=role,
            created_by=actor_id,
            updated_by=actor_id,
        )
        return await self.repo.create(user)

    async def get(self, user_id: uuid.UUID) -> User:
        user = await self.repo.get(user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user

    async def get_by_email(self, email: str) -> User | None:
        return await self.repo.get_by_email(email)

    async def list(self, offset: int = 0, limit: int = 100) -> Sequence[User]:
        return await self.repo.list(offset=offset, limit=limit)

    async def update(self, user_id: uuid.UUID, data: UserUpdate, *, actor_id: uuid.UUID) -> User:
        user = await self.get(user_id)
        fields = data.model_dump(exclude_unset=True)
        if fields.get("password"):
            fields["hashed_password"] = hash_password(fields.pop("password"))
        fields["updated_by"] = actor_id
        return await self.repo.update(user, **fields)

    async def delete(self, user_id: uuid.UUID) -> None:
        user = await self.get(user_id)
        await self.repo.delete(user)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_services_user.py -v`
Expected: 7 PASS

- [ ] **Step 6: Commit**

```bash
git add src/app/services tests/test_services_user.py
git commit -m "feat: cache helpers + UserService"
```

---

### Task 10: AuthService

**Files:**
- Create: `src/app/services/auth_service.py`
- Test: `tests/test_services_auth.py`

**Interfaces:**
- Consumes: `UserService` (Task 9), `security` functions (Task 5), `FakeRedis`, schemas (Task 8), `AuthError` (Task 6), `settings`.
- Produces: `AuthService(users: UserService, redis: Redis)` with:
  - `register(data: RegisterIn) -> User` — first user ever gets `UserRole.ADMIN`, rest `USER`.
  - `login(data: LoginIn) -> TokenPair` — raises `AuthError` on bad credentials or inactive user.
  - `refresh(raw_token: str) -> TokenPair` — single-use rotation: deletes old key before issuing new pair; raises `AuthError` on unknown/inactive.
  - `logout(raw_token: str) -> None` — deletes refresh key (idempotent).

- [ ] **Step 1: Write failing test**

```python
import pytest
from fakeredis.aioredis import FakeRedis

from app.core.exceptions import AuthError
from app.core.security import decode_access_token, hash_refresh_token
from app.repositories.user import UserRepository
from app.schemas.auth import LoginIn, RegisterIn
from app.services.auth_service import AuthService
from app.services.user_service import UserService
from app.models.user import UserRole


@pytest.fixture
async def redis():
    r = FakeRedis(decode_responses=True)
    yield r
    await r.aclose()


@pytest.fixture
def service(session, redis):
    return AuthService(UserService(UserRepository(session)), redis)


REG = RegisterIn(email="auth@b.co", password="longenough1")


async def test_first_user_is_admin_second_is_user(service):
    first = await service.register(REG)
    second = await service.register(RegisterIn(email="second@b.co", password="longenough1"))
    assert first.role is UserRole.ADMIN
    assert second.role is UserRole.USER


async def test_register_duplicate_raises(service):
    await service.register(REG)
    from app.core.exceptions import AlreadyExistsError

    with pytest.raises(AlreadyExistsError):
        await service.register(REG)


async def test_login_issues_pair_and_stores_hashed_refresh(service, redis):
    await service.register(REG)
    pair = await service.login(LoginIn(email="auth@b.co", password="longenough1"))
    payload = decode_access_token(pair.access_token)
    assert payload["type"] == "access"
    stored = await redis.get(f"refresh:{hash_refresh_token(pair.refresh_token)}")
    assert stored == str(payload["sub"])
    keys = await redis.keys("refresh:*")
    assert len(keys) == 1  # raw token never stored


async def test_login_wrong_password_raises(service):
    await service.register(REG)
    with pytest.raises(AuthError):
        await service.login(LoginIn(email="auth@b.co", password="wrongpassword"))


async def test_refresh_rotates_single_use(service, redis):
    await service.register(REG)
    old = await service.login(LoginIn(email="auth@b.co", password="longenough1"))

    new = await service.refresh(old.refresh_token)
    assert new.refresh_token != old.refresh_token
    assert await redis.get(f"refresh:{hash_refresh_token(old.refresh_token)}") is None
    reused = await redis.get(f"refresh:{hash_refresh_token(new.refresh_token)}")
    assert reused is not None

    with pytest.raises(AuthError):
        await service.refresh(old.refresh_token)  # replay blocked


async def test_logout_revokes(service, redis):
    await service.register(REG)
    pair = await service.login(LoginIn(email="auth@b.co", password="longenough1"))
    await service.logout(pair.refresh_token)
    assert await redis.keys("refresh:*") == []
    with pytest.raises(AuthError):
        await service.refresh(pair.refresh_token)
    await service.logout("never-existed")  # idempotent, no raise


async def test_inactive_user_cannot_login(session, redis):
    svc = AuthService(UserService(UserRepository(session)), redis)
    user = await svc.register(REG)
    user.is_active = False
    with pytest.raises(AuthError):
        await svc.login(LoginIn(email="auth@b.co", password="longenough1"))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_services_auth.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.auth_service'`

- [ ] **Step 3: Implement**

```python
import uuid

import redis.asyncio as aioredis

from app.core.config import settings
from app.core.exceptions import AuthError, NotFoundError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    verify_password,
)
from app.models.user import User, UserRole
from app.schemas.auth import LoginIn, RegisterIn, TokenPair
from app.services.user_service import UserService

REFRESH_PREFIX = "refresh:"


class AuthService:
    def __init__(self, users: UserService, redis: aioredis.Redis):
        self.users = users
        self.redis = redis

    async def register(self, data: RegisterIn) -> User:
        # Bootstrap: very first account becomes admin so deployments can administer themselves.
        count = await self.users.repo.count()
        role = UserRole.ADMIN if count == 0 else UserRole.USER
        return await self.users.create(data, role=role)

    async def login(self, data: LoginIn) -> TokenPair:
        user = await self.users.get_by_email(data.email)
        if user is None or not verify_password(data.password, user.hashed_password):
            raise AuthError("Invalid email or password")
        self._ensure_active(user)
        return await self._issue_tokens(user)

    async def refresh(self, raw_token: str) -> TokenPair:
        key = REFRESH_PREFIX + hash_refresh_token(raw_token)
        stored_user_id = await self.redis.get(key)
        if stored_user_id is None:
            raise AuthError("Invalid or expired refresh token")
        await self.redis.delete(key)  # rotation: refresh token is single-use
        try:
            user = await self.users.get(uuid.UUID(stored_user_id))
        except (NotFoundError, ValueError):
            raise AuthError("Invalid or expired refresh token")
        self._ensure_active(user)
        return await self._issue_tokens(user)

    async def logout(self, raw_token: str) -> None:
        await self.redis.delete(REFRESH_PREFIX + hash_refresh_token(raw_token))

    @staticmethod
    def _ensure_active(user: User) -> None:
        if not user.is_active:
            raise AuthError("User is inactive")

    async def _issue_tokens(self, user: User) -> TokenPair:
        raw_refresh, hashed = generate_refresh_token()
        await self.redis.set(
            REFRESH_PREFIX + hashed,
            str(user.id),
            ex=settings.refresh_token_expire_days * 86400,
        )
        return TokenPair(
            access_token=create_access_token(str(user.id), user.role.value),
            refresh_token=raw_refresh,
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_services_auth.py -v`
Expected: 7 PASS

- [ ] **Step 5: Full suite check**

Run: `uv run pytest -q`
Expected: all previous tasks still green.

- [ ] **Step 6: Commit**

```bash
git add src/app/services/auth_service.py tests/test_services_auth.py
git commit -m "feat: AuthService — register/login/refresh rotation/logout"
```

---

### Task 11: Dependencies + app assembly + health endpoint

**Files:**
- Create: `src/app/deps.py`
- Create: `src/app/api/v1/router.py`
- Create: `src/app/api/v1/health.py`
- Create: `src/app/main.py`
- Modify: `tests/conftest.py` (add `client` fixture overriding deps)
- Test: `tests/test_health.py`

**Interfaces:**
- Consumes: everything so far.
- Produces:
  - `app.deps`: `get_user_repo(session=Depends(get_db)) -> UserRepository`, `get_user_service(...) -> UserService`, `get_auth_service(...) -> AuthService`, `get_current_user(credentials, repo) -> User` (raises `AuthError` on missing/garbage/expired token or unknown/inactive user), `require_admin(user=Depends(get_current_user)) -> User` (raises `PermissionDeniedError`).
  - `app.api.v1.health`: router with `GET /health` → `{"status": "ok"}` after `SELECT 1` + `redis.ping()`.
  - `app.api.v1.router`: `router` mounting domain routers under prefix `/api/v1`.
  - `app.main`: `create_app() -> FastAPI` (CORS from settings, exception handlers, `/api/v1` router) and module-level `app`. Lifespan disposes engine + closes Redis.

- [ ] **Step 1: Extend `tests/conftest.py` — append below existing fixtures**

```python
from httpx import ASGITransport, AsyncClient
from fakeredis.aioredis import FakeRedis

from app.core.db import get_db
from app.core.redis import get_redis
from app.main import create_app


@pytest.fixture
async def redis():
    r = FakeRedis(decode_responses=True)
    yield r
    await r.aclose()


@pytest.fixture
async def client(session_maker, redis):
    async def override_get_db():
        async with session_maker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = lambda: redis
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
```

- [ ] **Step 2: Write failing test**

```python
async def test_health(client):
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/test_health.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.main'`

- [ ] **Step 4: Implement `src/app/deps.py`**

```python
import uuid

import jwt
import redis.asyncio as aioredis
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.exceptions import AuthError, PermissionDeniedError
from app.core.redis import get_redis
from app.core.security import decode_access_token
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.services.auth_service import AuthService
from app.services.user_service import UserService

_bearer = HTTPBearer(auto_error=False)


def get_user_repo(session: AsyncSession = Depends(get_db)) -> UserRepository:
    return UserRepository(session)


def get_user_service(repo: UserRepository = Depends(get_user_repo)) -> UserService:
    return UserService(repo)


def get_auth_service(
    users: UserService = Depends(get_user_service),
    redis: aioredis.Redis = Depends(get_redis),
) -> AuthService:
    return AuthService(users, redis)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    repo: UserRepository = Depends(get_user_repo),
) -> User:
    if credentials is None:
        raise AuthError("Not authenticated")
    try:
        payload = decode_access_token(credentials.credentials)
        if payload.get("type") != "access":
            raise AuthError("Invalid token type")
        user_id = uuid.UUID(payload["sub"])
    except jwt.PyJWTError:
        raise AuthError("Invalid or expired token")
    except (KeyError, ValueError):
        raise AuthError("Invalid token payload")
    user = await repo.get(user_id)
    if user is None:
        raise AuthError("User no longer exists")
    if not user.is_active:
        raise AuthError("User is inactive")
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise PermissionDeniedError("Admin privileges required")
    return current_user
```

- [ ] **Step 5: Implement `src/app/api/v1/health.py`**

```python
from redis.asyncio import Redis
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.redis import get_redis

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(
    session: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> dict[str, str]:
    await session.execute(text("SELECT 1"))
    await redis.ping()
    return {"status": "ok"}
```

- [ ] **Step 6: Implement `src/app/api/v1/router.py`**

```python
from fastapi import APIRouter

from app.api.v1.health import router as health_router

router = APIRouter(prefix="/api/v1")
router.include_router(health_router)
```

- [ ] **Step 7: Implement `src/app/main.py`**

```python
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router as api_v1_router
from app.core.config import settings
from app.core.db import engine
from app.core.exceptions import register_exception_handlers
from app.core.redis import redis_client


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()
    await redis_client.aclose()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(api_v1_router)
    return app


app = create_app()
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `uv run pytest tests/test_health.py -v`
Expected: PASS

- [ ] **Step 9: Full suite + lint**

Run: `uv run pytest -q && uv run ruff check .`
Expected: green.

- [ ] **Step 10: Commit**

```bash
git add src/app/deps.py src/app/api src/app/main.py tests/conftest.py tests/test_health.py
git commit -m "feat: deps, app factory, health endpoint"
```

---

### Task 12: Auth endpoints (`api/v1/auth/auth.py`)

**Files:**
- Create: `src/app/api/v1/auth/__init__.py`
- Create: `src/app/api/v1/auth/auth.py`
- Modify: `src/app/api/v1/router.py` (mount auth router)
- Test: `tests/test_api_auth.py`

**Interfaces:**
- Consumes: `AuthService` dep (Task 11), `RegisterIn`/`LoginIn`/`TokenPair`/`RefreshIn` (Task 8), `UserRead` (Task 8), `get_current_user` (Task 11).
- Produces: routes mounted at `/api/v1/auth`:
  - `POST /register` → 201 `UserRead` (first user admin)
  - `POST /login` → 200 `TokenPair`
  - `POST /refresh` → 200 `TokenPair`
  - `POST /logout` → 204 (body: `RefreshIn`)
  - `GET /me` → 200 `UserRead` (requires Bearer token)
- Router export: `from app.api.v1.auth.auth import router as auth_router`.

- [ ] **Step 1: Mount point — modify `src/app/api/v1/router.py`**

Replace file content with:

```python
from fastapi import APIRouter

from app.api.v1.auth.auth import router as auth_router
from app.api.v1.health import router as health_router

router = APIRouter(prefix="/api/v1")
router.include_router(health_router)
router.include_router(auth_router)
```

- [ ] **Step 2: Write failing test**

```python
REGISTER = {"email": "api-auth@b.co", "password": "longenough1", "full_name": "API"}


async def _register_and_login(client) -> dict:
    reg = await client.post("/api/v1/auth/register", json=REGISTER)
    assert reg.status_code == 201
    login = await client.post(
        "/api/v1/auth/login", json={"email": REGISTER["email"], "password": REGISTER["password"]}
    )
    assert login.status_code == 200
    return login.json()


async def test_register_first_user_admin(client):
    resp = await client.post("/api/v1/auth/register", json=REGISTER)
    assert resp.status_code == 201
    assert resp.json()["role"] == "admin"
    assert "id" in resp.json()
    assert "hashed_password" not in resp.json()


async def test_register_duplicate_conflict(client):
    await client.post("/api/v1/auth/register", json=REGISTER)
    resp = await client.post("/api/v1/auth/register", json=REGISTER)
    assert resp.status_code == 409
    assert resp.json()["code"] == "already_exists"


async def test_register_validation_error(client):
    resp = await client.post("/api/v1/auth/register", json={"email": "bad", "password": "x"})
    assert resp.status_code == 422


async def test_login_ok_and_wrong_password(client):
    tokens = await _register_and_login(client)
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"] and tokens["refresh_token"]
    bad = await client.post(
        "/api/v1/auth/login", json={"email": REGISTER["email"], "password": "wrongpassword"}
    )
    assert bad.status_code == 401


async def test_me_requires_and_accepts_token(client):
    anon = await client.get("/api/v1/auth/me")
    assert anon.status_code == 401

    tokens = await _register_and_login(client)
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == REGISTER["email"]


async def test_me_rejects_garbage_token(client):
    resp = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"})
    assert resp.status_code == 401


async def test_full_refresh_logout_flow(client):
    tokens = await _register_and_login(client)

    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    new_tokens = refreshed.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert replay.status_code == 401

    out = await client.post("/api/v1/auth/logout", json={"refresh_token": new_tokens["refresh_token"]})
    assert out.status_code == 204

    dead = await client.post("/api/v1/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]})
    assert dead.status_code == 401
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/test_api_auth.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.api.v1.auth'`

- [ ] **Step 4: Implement `src/app/api/v1/auth/auth.py`**

```python
from fastapi import APIRouter, Depends, Response, status

from app.deps import get_auth_service, get_current_user
from app.models.user import User
from app.schemas.auth import LoginIn, RefreshIn, RegisterIn, TokenPair
from app.schemas.user import UserRead
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(
    data: RegisterIn,
    service: AuthService = Depends(get_auth_service),
) -> User:
    return await service.register(data)


@router.post("/login", response_model=TokenPair)
async def login(
    data: LoginIn,
    service: AuthService = Depends(get_auth_service),
) -> TokenPair:
    return await service.login(data)


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    data: RefreshIn,
    service: AuthService = Depends(get_auth_service),
) -> TokenPair:
    return await service.refresh(data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    data: RefreshIn,
    service: AuthService = Depends(get_auth_service),
) -> Response:
    await service.logout(data.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserRead)
async def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
```

Create empty `src/app/api/v1/auth/__init__.py`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_api_auth.py -v`
Expected: 7 PASS

- [ ] **Step 6: Full suite + lint + commit**

Run: `uv run pytest -q && uv run ruff check .`

```bash
git add src/app/api/v1 tests/test_api_auth.py
git commit -m "feat: auth endpoints — register/login/refresh/logout/me"
```

---

### Task 13: Users endpoints (`api/v1/user/user.py`)

**Files:**
- Create: `src/app/api/v1/user/__init__.py`
- Create: `src/app/api/v1/user/user.py`
- Modify: `src/app/api/v1/router.py` (mount user router)
- Test: `tests/test_api_users.py`

**Interfaces:**
- Consumes: `UserService` dep, `get_current_user`, `require_admin` (Task 11); `UserCreate`/`UserAdminCreate`/`UserUpdate`/`UserRead` (Task 8).
- Produces: routes mounted at `/api/v1/users`:
  - `GET ""` → list (query `offset: int = 0`, `limit: int = 100` capped at 100) — admin only
  - `POST ""` → 201 create with arbitrary role (`UserAdminCreate`) — admin only
  - `GET /{user_id}` — authenticated
  - `PATCH /{user_id}` → self-or-admin (`UserUpdate`)
  - `DELETE /{user_id}` → 204 — admin only
- Router export: `from app.api.v1.user.user import router as user_router`.

- [ ] **Step 1: Mount point — final `src/app/api/v1/router.py`**

```python
from fastapi import APIRouter

from app.api.v1.auth.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.api.v1.user.user import router as user_router

router = APIRouter(prefix="/api/v1")
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(user_router)
```

- [ ] **Step 2: Write failing test**

```python
import uuid

from app.models.user import UserRole

OTHER = {"email": "other@b.co", "password": "longenough1"}


async def _tokens(client, email: str) -> dict:
    await client.post("/api/v1/auth/register", json={"email": email, "password": "longenough1"})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "longenough1"})
    return resp.json()


async def _admin_headers(client) -> dict:
    # First registered user is admin per bootstrap rule.
    return {"Authorization": f"Bearer {(await _tokens(client, 'admin@b.co'))['access_token']}"}


async def _user_headers(client) -> dict:
    return {"Authorization": f"Bearer {(await _tokens(client, OTHER['email']))['access_token']}"}


async def test_list_users_admin_only(client):
    await _tokens(client, OTHER["email"])  # ensure non-admin exists
    admin = await _admin_headers(client)
    resp = await client.get("/api/v1/users", headers=admin)
    assert resp.status_code == 200
    emails = [u["email"] for u in resp.json()]
    assert "admin@b.co" in emails and OTHER["email"] in emails


async def test_list_users_forbidden_for_user(client):
    await _admin_headers(client)  # admin exists
    user = await _user_headers(client)
    resp = await client.get("/api/v1/users", headers=user)
    assert resp.status_code == 403
    assert resp.json()["code"] == "permission_denied"


async def test_admin_creates_user_with_role(client):
    admin = await _admin_headers(client)
    resp = await client.post(
        "/api/v1/users",
        headers=admin,
        json={"email": "made@b.co", "password": "longenough1", "role": "admin"},
    )
    assert resp.status_code == 201
    assert resp.json()["role"] == "admin"


async def test_get_user_by_id_authenticated(client):
    user = await _user_headers(client)
    me = await client.get("/api/v1/auth/me", headers=user)
    uid = me.json()["id"]
    resp = await client.get(f"/api/v1/users/{uid}", headers=user)
    assert resp.status_code == 200
    assert resp.json()["id"] == uid


async def test_patch_self_allowed_other_denied(client):
    admin = await _admin_headers(client)
    user = await _user_headers(client)
    uid = (await client.get("/api/v1/auth/me", headers=user)).json()["id"]
    admin_id = (await client.get("/api/v1/auth/me", headers=admin)).json()["id"]

    ok = await client.patch(
        f"/api/v1/users/{uid}", headers=user, json={"full_name": "Me Updated"}
    )
    assert ok.status_code == 200 and ok.json()["full_name"] == "Me Updated"

    denied = await client.patch(
        f"/api/v1/users/{admin_id}", headers=user, json={"full_name": "Hax"}
    )
    assert denied.status_code == 403

    admin_patch = await client.patch(
        f"/api/v1/users/{uid}", headers=admin, json={"full_name": "By Admin"}
    )
    assert admin_patch.status_code == 200


async def test_patch_password_rehash(client):
    user = await _user_headers(client)
    uid = (await client.get("/api/v1/auth/me", headers=user)).json()["id"]
    resp = await client.patch(f"/api/v1/users/{uid}", headers=user, json={"password": "changed123"})
    assert resp.status_code == 200
    relogin = await client.post(
        "/api/v1/auth/login", json={"email": OTHER["email"], "password": "changed123"}
    )
    assert relogin.status_code == 200


async def test_delete_admin_only(client):
    await _admin_headers(client)
    user = await _user_headers(client)
    uid = (await client.get("/api/v1/auth/me", headers=user)).json()["id"]
    admin = {"Authorization": f"Bearer {(await client.post('/api/v1/auth/login', json={'email': 'admin@b.co', 'password': 'longenough1'})).json()['access_token']}"}

    forbidden = await client.delete(f"/api/v1/users/{uid}", headers=user)
    assert forbidden.status_code == 403

    ok = await client.delete(f"/api/v1/users/{uuid.uuid4()}", headers=admin)
    assert ok.status_code == 404

    deleted = await client.delete(f"/api/v1/users/{uid}", headers=admin)
    assert deleted.status_code == 204
    gone = await client.get(f"/api/v1/users/{uid}", headers=admin)
    assert gone.status_code == 404


def test_role_values_documented():
    assert {r.value for r in UserRole} == {"user", "admin"}
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/test_api_users.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.api.v1.user'`

- [ ] **Step 4: Implement `src/app/api/v1/user/user.py`**

```python
import uuid

from fastapi import APIRouter, Depends, Response, status

from app.core.exceptions import PermissionDeniedError
from app.deps import get_current_user, get_user_service, require_admin
from app.models.user import User, UserRole
from app.schemas.user import UserAdminCreate, UserRead, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserRead])
async def list_users(
    offset: int = 0,
    limit: int = 100,
    _: User = Depends(require_admin),
    service: UserService = Depends(get_user_service),
) -> list[User]:
    return list(await service.list(offset=max(offset, 0), limit=min(limit, 100)))


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserAdminCreate,
    admin: User = Depends(require_admin),
    service: UserService = Depends(get_user_service),
) -> User:
    return await service.create(data, actor_id=admin.id, role=data.role)


@router.get("/{user_id}", response_model=UserRead)
async def get_user(
    user_id: uuid.UUID,
    _: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
) -> User:
    return await service.get(user_id)


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: uuid.UUID,
    data: UserUpdate,
    current_user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
) -> User:
    if current_user.id != user_id and current_user.role != UserRole.ADMIN:
        raise PermissionDeniedError("You may only update your own profile")
    return await service.update(user_id, data, actor_id=current_user.id)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: uuid.UUID,
    _: User = Depends(require_admin),
    service: UserService = Depends(get_user_service),
) -> Response:
    await service.delete(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
```

Create empty `src/app/api/v1/user/__init__.py`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_api_users.py -v`
Expected: 8 PASS

- [ ] **Step 6: Full suite + lint + commit**

Run: `uv run pytest -q && uv run ruff check .`

```bash
git add src/app/api/v1 tests/test_api_users.py
git commit -m "feat: users endpoints — CRUD with role guards"
```

---

### Task 14: Alembic migrations

**Files:**
- Create: `alembic.ini`
- Create: `alembic/env.py`
- Create: `alembic/script.py.mako`
- Create: `alembic/versions/0001_create_users.py`
- Create: `alembic/versions/__init__.py`? No — versions dir needs no init. Skip.
- Create: `alembic/__init__.py`? Not required for alembic's own loader. Skip both inits.

**Interfaces:**
- Consumes: `settings.database_url` (Task 2), `Base.metadata` (Task 3).
- Produces: `uv run alembic upgrade head` creates `users` table in Postgres matching models exactly; `uv run alembic downgrade base` reverses.

- [ ] **Step 1: Write `alembic.ini`**

```ini
[alembic]
script_location = alembic
prepend_sys_path = src
version_path_separator = os

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARNING
handlers = console
qualname =

[logger_sqlalchemy]
level = WARNING
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

Note: no `sqlalchemy.url` here — `env.py` injects it from settings.

- [ ] **Step 2: Write `alembic/env.py` (async template)**

```python
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.config import settings
from app.models.base import Base
from app.models.user import User  # noqa: F401 — imported for metadata side effects

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 3: Write `alembic/script.py.mako`**

```mako
"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
${imports if imports else ""}

revision: str = ${repr(up_revision)}
down_revision: str | None = ${repr(down_revision)}
branch_labels: str | Sequence[str] | None = ${repr(branch_labels)}
depends_on: str | Sequence[str] | None = ${repr(depends_on)}


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
```

- [ ] **Step 4: Write initial migration `alembic/versions/0001_create_users.py`**

Handwritten (deterministic, no live DB needed):

```python
"""create users table

Revision ID: 0001
Revises:
Create Date: 2026-08-26
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "role",
            sa.Enum("user", "admin", name="user_role", native_enum=False),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
```

Note: `native_enum=False` keeps the migration portable (VARCHAR + CHECK) and avoids Postgres enum-type drop ordering pain on downgrade; SQLAlchemy's runtime type stays compatible either way.

- [ ] **Step 5: Verify against real Postgres (requires Docker)**

Run: `docker compose up -d postgres redis`
Run: `uv run alembic upgrade head`
Expected: `Running upgrade  -> 0001, create users table`

Verify roundtrip:

```bash
uv run alembic downgrade base && uv run alembic upgrade head
```

Expected: downgrade drops table, upgrade recreates.

Smoke-check ORM against PG:

```bash
uv run python -c "
import asyncio
from app.core.db import SessionLocal
from app.models.user import User, UserRole

async def main():
    async with SessionLocal() as s:
        u = User(email='smoke@test.dev', hashed_password='x')
        s.add(u); await s.commit(); await s.refresh(u)
        print('pg smoke:', u.id, u.role is UserRole.USER)
        await s.delete(u); await s.commit()

asyncio.run(main())
"
```

Expected: prints `pg smoke: <uuid> True`.

If Docker unavailable: skip Step 5, mark in PR description — CI with services should run it.

- [ ] **Step 6: Full suite still green (sqlite path unaffected)**

Run: `uv run pytest -q`
Expected: green.

- [ ] **Step 7: Commit**

```bash
git add alembic.ini alembic
git commit -m "feat: alembic async setup + initial users migration"
```

---

### Task 15: README + final sweep

**Files:**
- Create: `README.md`

**Interfaces:**
- Consumes: everything.
- Produces: docs a new developer follows to run the project.

- [ ] **Step 1: Write `README.md`**

```markdown
# FastAPI Base

Production-grade async starter: **FastAPI + SQLAlchemy 2.0 (asyncpg) + Alembic + PostgreSQL + Redis**, JWT auth with refresh-token rotation, enum roles, layered architecture (router → service → repository).

## Quickstart

```bash
# 1. Install deps (creates .venv)
uv sync

# 2. Start infrastructure
docker compose up -d

# 3. Configure
cp .env.example .env   # set a real JWT_SECRET_KEY!

# 4. Migrate
uv run alembic upgrade head

# 5. Run
uv run uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs

## First admin

The **first user registered via `POST /api/v1/auth/register` becomes admin**. Every later registration is a regular user.

## Auth model

| Token | Form | Storage | Lifetime |
|---|---|---|---|
| Access | JWT (sub, role, exp) | stateless | 30 min |
| Refresh | opaque random string | SHA-256 hash in Redis, single-use, rotated on refresh | 14 days |

Logout deletes the stored hash → server-side revocation.

## Layout

```
src/app/
├── core/          # config, db, redis, security, exceptions
├── models/        # SQLAlchemy models + Base/mixins (timestamps, audit columns)
├── schemas/       # pydantic request/response models
├── repositories/  # GenericRepository + per-model repos (flush-only)
├── services/      # business logic + cache helpers
├── api/v1/        # routers by domain: auth/, user/, health
└── main.py        # app factory + lifespan
alembic/           # async migrations
tests/             # pytest: sqlite in-memory + fakeredis (no Docker needed)
```

## Common commands

```bash
uv run pytest -q                 # tests (no Docker needed)
uv run alembic revision --autogenerate -m "msg"   # new migration
uv run alembic upgrade head      # apply
uv run ruff check . --fix        # lint
```

## Adding a feature (copy the pattern)

1. Model in `models/` (inherit `BaseModel` → timestamps + audit columns free).
2. Schemas in `schemas/`.
3. Repository: subclass `GenericRepository[YourModel]`, add custom queries.
4. Service: business rules, raise domain exceptions from `core/exceptions.py`.
5. Deps in `deps.py` if needed; thin router in `api/v1/<domain>/<domain>.py`; mount in `api/v1/router.py`.
6. `alembic revision --autogenerate -m "..."` → review → upgrade.
```

- [ ] **Step 2: Final verification sweep**

Run: `uv run pytest -q` → all green
Run: `uv run ruff check .` → clean
Run: `ls src/app/api/v1` → `auth  health.py  router.py  user`

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: quickstart, auth model, extension pattern"
```
