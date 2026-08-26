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
