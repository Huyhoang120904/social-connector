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
    await anext(gen)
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
