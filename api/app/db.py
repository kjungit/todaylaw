"""비동기 엔진 / 세션."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings, get_settings

# Supabase 트랜잭션 풀러(Supavisor). 연결을 요청마다 갈아 끼우므로 prepared statement 를 쓰면
# "prepared statement ... does not exist" 가 난다.
TRANSACTION_POOLER_PORT = 6543

CONNECT_TIMEOUT = 10  # 초

# 읽기만 하는 조회 API. GET 이어도 관리자·인증은 넣지 않는다.
READ_PREFIXES = (
    "/api/laws",
    "/api/bills",
    "/api/calendar",
    "/api/items",
    "/api/search",
    "/api/sitemap",
    "/api/popular",
    "/api/health",
)


def pooler_connect_args(url: str) -> dict[str, Any]:
    """트랜잭션 풀러면 prepared statement 를 쓰지 않는다.

    DB 는 도쿄, API 는 서울이라 왕복이 40ms 다. asyncpg 는 캐시를 끄면 조회 하나에 세 번 왕복해서
    (prepare · 실행 · 정리, 120ms) 상세 하나가 1.5초였다. psycopg 는 한 번에 보낸다.
    """
    if make_url(url).port != TRANSACTION_POOLER_PORT:
        return {}
    return {"prepare_threshold": None}


def engine_options(settings: Settings) -> dict[str, Any]:
    return {
        "echo": False,
        "pool_pre_ping": True,
        # 새 연결마다 hstore 타입을 찾는 왕복을 없앤다 (hstore 를 안 쓴다)
        "use_native_hstore": False,
        "connect_args": {
            "connect_timeout": CONNECT_TIMEOUT,
            **pooler_connect_args(settings.database_url),
        },
        "pool_size": settings.db_pool_size,
        "max_overflow": settings.db_max_overflow,
    }


_settings = get_settings()

engine = create_async_engine(_settings.database_url, **engine_options(_settings))
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
# 같은 연결 풀을 쓰되 BEGIN · ROLLBACK 왕복이 없다. 조회 전용.
ReadSessionLocal = async_sessionmaker(
    engine.execution_options(isolation_level="AUTOCOMMIT"),
    expire_on_commit=False,
    class_=AsyncSession,
)


def is_read(method: str, path: str) -> bool:
    return method == "GET" and any(path == p or path.startswith(f"{p}/") for p in READ_PREFIXES)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    maker = ReadSessionLocal if is_read(request.method, request.url.path) else SessionLocal
    async with maker() as session:
        yield session


# 라우터에서 반복되는 의존성 주입을 한 곳에 모은다.
SessionDep = Annotated[AsyncSession, Depends(get_session)]
