"""테스트 픽스처.

DB 테스트는 `todaylaw_test` 데이터베이스를 매 세션마다 새로 만든다.
개발용 DB(`todaylaw`)를 건드리지 않기 위함이다.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_DB = "todaylaw_test"

os.environ.setdefault("DATA_SOURCE", "fixture")
os.environ.setdefault("AI_PROVIDER", "stub")

ADMIN_URL = "postgresql+asyncpg://todaylaw:todaylaw@localhost:5432/postgres"
TEST_URL = f"postgresql+asyncpg://todaylaw:todaylaw@localhost:5432/{TEST_DB}"
os.environ["DATABASE_URL"] = TEST_URL
# 테스트마다 데이터를 새로 넣으므로 응답 캐시가 켜져 있으면 이전 테스트 응답이 샌다.
# 캐시 자체는 test_cache.py 가 전용 앱으로 검증한다.
os.environ["API_CACHE_TTL"] = "0"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return REPO_ROOT / ".fixtures"


@pytest_asyncio.fixture(scope="session")
async def db_engine():
    """테스트 DB를 새로 만들고 스키마를 올린다."""
    admin = create_async_engine(ADMIN_URL, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with admin.connect() as conn:
        from sqlalchemy import text

        await conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        await conn.execute(text(f"CREATE DATABASE {TEST_DB}"))
    await admin.dispose()

    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    from app.models import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def session(db_engine) -> AsyncIterator[AsyncSession]:
    """매 테스트마다 모든 테이블을 비우고 시작한다."""
    from sqlalchemy import text

    from app.models import Base

    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    async with db_engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))

    maker = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    async with maker() as s:
        yield s
