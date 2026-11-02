"""비동기 엔진 / 세션."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated, Any
from uuid import uuid4

from fastapi import Depends
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings, get_settings

# Supabase 트랜잭션 풀러(Supavisor). 연결을 요청마다 갈아 끼우므로 prepared statement 를 쓰면
# "prepared statement ... does not exist" 가 난다.
TRANSACTION_POOLER_PORT = 6543


def pooler_connect_args(url: str) -> dict[str, Any]:
    """트랜잭션 풀러면 asyncpg 의 prepared statement 캐시를 끄고 이름을 매번 새로 만든다."""
    if make_url(url).port != TRANSACTION_POOLER_PORT:
        return {}
    return {
        "statement_cache_size": 0,  # asyncpg 자체 캐시
        "prepared_statement_cache_size": 0,  # SQLAlchemy dialect 캐시
        "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
    }


def engine_options(settings: Settings) -> dict[str, Any]:
    options: dict[str, Any] = {"echo": False, "pool_pre_ping": True}
    connect_args = pooler_connect_args(settings.database_url)
    if connect_args:
        options["connect_args"] = connect_args
    options["pool_size"] = settings.db_pool_size
    options["max_overflow"] = settings.db_max_overflow
    return options


_settings = get_settings()

engine = create_async_engine(_settings.database_url, **engine_options(_settings))
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


# 라우터에서 반복되는 의존성 주입을 한 곳에 모은다.
SessionDep = Annotated[AsyncSession, Depends(get_session)]
