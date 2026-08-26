# FastAPI Application Base — Design

Date: 2026-08-26
Status: Approved (chat), pending spec review

## Purpose

Production-grade starter for async FastAPI services backed by PostgreSQL and Redis.
Ships with JWT auth (access + refresh), user management, enum roles, migrations,
caching helpers, and a test setup that runs without Docker.

## Stack

| Concern | Choice |
|---|---|
| Runtime | Python 3.12, `uv` package manager |
| Web | FastAPI + uvicorn[standard] |
| ORM | SQLAlchemy 2.0 async (`asyncpg` driver) |
| Migrations | Alembic (async env) |
| Cache/tokens | `redis.asyncio` client |
| Settings | pydantic-settings, `.env` driven |
| Passwords | pwdlib (argon2/bcrypt) |
| Tokens | PyJWT |
| Tests | pytest + pytest-asyncio + httpx ASGI; aiosqlite + fakeredis via dependency overrides |
| Lint/format | ruff |
| Local infra | docker-compose: postgres:16, redis:7 |

## Layout

```
src/app/
├── main.py              # app factory + lifespan (engine/redis lifecycle)
├── core/
│   ├── config.py        # Settings(BaseSettings): db url, redis url, jwt secrets/TTLs
│   ├── db.py            # create_async_engine, async_sessionmaker
│   ├── redis.py         # redis client provider
│   ├── security.py      # hash_password/verify_password, create/decode access token, refresh token gen/hash
│   └── exceptions.py    # domain exceptions + FastAPI exception handlers
├── db/
│   ├── base.py          # DeclarativeBase
│   └── mixins.py        # TimestampMixin, AuditMixin (see Key Decisions #3)
├── repository.py        # GenericRepository[Model]: get, get_by, list (paginated), create,
│                        #   update, delete — all async, holds AsyncSession (domain-agnostic)
├── deps.py              # get_db, get_redis, get_current_user, require_role
├── cache.py             # cache_get/cache_set/cache_delete (JSON values) over shared Redis client
└── domains/
    ├── auth/
    │   ├── auth.py      # router: POST /auth/register (public signup), /auth/login,
    │   │                #   /auth/refresh, /auth/logout; GET /auth/me
    │   ├── schemas.py   # LoginIn, RegisterIn, TokenPair, RefreshIn
    │   └── service.py   # register, login, rotate refresh, logout (revoke) — via UserRepository
    ├── user/
    │   ├── user.py      # router: users CRUD; admin-only list/delete via require_admin
    │   ├── models.py    # User: id UUID, email unique, hashed_password, full_name, is_active,
    │   │                #   role enum; TimestampMixin + AuditMixin
    │   ├── schemas.py   # UserCreate, UserRead, UserUpdate
    │   ├── repository.py# UserRepository(GenericRepository[User]): get_by_email
    │   └── service.py   # create/get/update/list, uniqueness checks — via UserRepository
    └── health/
        └── health.py    # GET /health: DB + Redis ping
api/router.py           # mounts domain routers under /api/v1
alembic/
├── env.py              # async engine from settings, target_metadata wired
└── versions/
tests/
├── conftest.py         # app fixture w/ dependency_overrides, aiosqlite in-memory, fakeredis
├── test_auth.py        # login/refresh/logout/me contract tests
├── test_users.py       # CRUD + role guard tests
└── test_health.py
docker-compose.yml      # postgres + redis, ports exposed for dev
pyproject.toml          # deps, ruff, pytest config; src layout
.env.example            # all settings keys documented
README.md               # setup: uv sync, compose up, alembic upgrade head, uvicorn run, pytest
```

## Key Decisions

1. **Three layers: router → service → repository, grouped by domain.** Each feature lives in
   `domains/<name>/`: `<name>.py` router, `schemas.py`, `service.py`, plus `models.py` and
   `repository.py` when the domain owns tables. Cross-domain infrastructure (generic repo, cache,
   security) stays at app level. Routers stay thin (parse → call service → return). Services own
   business rules and receive a repository, not a raw session. `GenericRepository[Model]`
   (`app/repository.py`) covers CRUD once; concrete repos add model-specific queries
   (`get_by_email`). Services stay persistence-agnostic — swap/mocking the repo tests business
   logic without a DB.
2. **Dependency wiring.** `deps.py`: `get_db` → session; repo factories take the session;
   services built per-request from these deps. Tests override deps the same way for repos as for
   Redis.
3. **Audit column mixins.** `db/mixins.py`:
   - `TimestampMixin`: `created_at` / `updated_at` (timezone-aware, `server_default=now()`,
     `onupdate=now()`).
   - `AuditMixin`: `created_by` / `updated_by` — nullable UUID FKs → `user.id`, `ON DELETE SET NULL`.
   - Default model base applies both; pure reference tables can opt out by using bare `Base`.
   - Services populate `_by` columns from the authenticated user; DB defaults never guess identity.
4. **Token model.** Access token: stateless JWT, short TTL (30 min default), carries `sub` (user id),
   `role`, `exp`. Refresh token: opaque `secrets.token_urlsafe`, stored **hashed** (sha256) in Redis
   key `refresh:<hash>` → user_id, TTL = refresh lifetime (14 d default). Rotation on every refresh;
   logout deletes the key → server-side revocation.
5. **Roles.** `UserRole` str-enum on User (`user`, `admin`). Guards are dependencies:
   `require_admin = Depends(get_current_user)` + role check → 403. No permission tables.
6. **Caching.** `cache_get(key) / cache_set(key, value, ttl)` JSON helpers over the shared Redis
   client. Keys namespaced by domain (`user:<id>`, etc.). Invalidation is explicit in services.
7. **Background work.** FastAPI `BackgroundTasks`. Jobs are plain async functions in services;
   no worker process. Upgrade path: arq/Celery when jobs outgrow request scope — call sites change,
   job functions don't.
8. **Errors.** Domain exceptions (`NotFound`, `AlreadyExists`, `AuthError`) raised by services;
   central handlers translate to consistent JSON `{detail, code}` with correct status codes.
9. **Config.** One `Settings` class, frozen, loaded once at import of `core.config`; `.env.example`
   documents every key. Secrets never hardcoded.
10. **Testing without Docker.** `conftest` overrides `get_db` → aiosqlite in-memory engine (same
   models, `create_all` per test) and `get_redis` → fakeredis. Contract-level endpoint tests plus
   full login→refresh→logout flow test.

## Data Flow (request path)

```
Request → route (api/v1) → deps (auth/db/repo) → service (business rules)
        → repository (queries) / Redis → schemas (response validation) → JSON
```

## Error Handling

| Case | Status |
|---|---|
| Domain NotFound | 404 |
| Uniqueness conflict | 409 |
| Bad credentials / invalid token | 401 |
| Insufficient role | 403 |
| Validation | 422 (FastAPI default) |
| Unexpected | 500 handler, logged, no internals leaked |

## Testing

- Each endpoint: happy path + one failure mode.
- Auth flow integration test: register → login → use access token → refresh (old revoked)
  → logout → old refresh rejected.
- Role guard test: non-admin on admin route → 403.

## Out of Scope (deliberate)

- Email verification, password reset flows
- Full RBAC tables, audit logging
- Rate limiting (add middleware later if needed)
- Background worker process (arq/Celery)
