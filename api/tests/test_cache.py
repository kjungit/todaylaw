"""목록 응답 메모리 캐시 (app/cache.py).

실제 앱에는 conftest 가 API_CACHE_TTL=0 으로 캐시를 꺼 두므로,
여기서는 전용 미니 앱에 미들웨어만 끼워 동작을 검증한다.
"""

from __future__ import annotations

import pytest_asyncio
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from app.cache import MAX_OFFSET, PageCacheMiddleware, TTLCache


def _app() -> tuple[FastAPI, dict[str, int]]:
    app = FastAPI()
    calls = {"n": 0}

    @app.get("/api/bills")
    async def bills(offset: int = 0, period: str = "month"):
        calls["n"] += 1
        return {"call": calls["n"], "offset": offset, "period": period}

    @app.get("/api/bills/missing")
    async def missing():
        calls["n"] += 1
        raise HTTPException(404)

    @app.get("/api/items/law/1")
    async def detail():
        calls["n"] += 1
        return {"call": calls["n"]}

    app.add_middleware(PageCacheMiddleware, ttl=60)
    return app, calls


@pytest_asyncio.fixture
async def client():
    app, calls = _app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        c.calls = calls
        yield c


async def test_second_request_is_served_from_cache(client):
    first = await client.get("/api/bills?period=month")
    second = await client.get("/api/bills?period=month")
    assert first.headers["x-cache"] == "miss"
    assert second.headers["x-cache"] == "hit"
    assert second.headers["cache-control"] == "public, max-age=60"
    assert first.json() == second.json()  # 본문이 그대로 재사용된다
    assert client.calls["n"] == 1


async def test_different_query_is_a_different_key(client):
    await client.get("/api/bills?period=month")
    other = await client.get("/api/bills?period=week")
    assert other.headers["x-cache"] == "miss"
    assert client.calls["n"] == 2


async def test_deep_offset_and_unlisted_paths_bypass_cache(client):
    deep = f"/api/bills?offset={MAX_OFFSET + 1}"
    assert (await client.get(deep)).headers.get("x-cache") is None
    assert (await client.get(deep)).headers.get("x-cache") is None
    assert (await client.get("/api/items/law/1")).headers.get("x-cache") is None
    assert client.calls["n"] == 3


async def test_errors_are_not_cached(client):
    assert (await client.get("/api/bills/missing")).status_code == 404
    assert (await client.get("/api/bills/missing")).status_code == 404
    assert client.calls["n"] == 2


def test_ttl_cache_expires_and_evicts_oldest():
    clock = {"t": 0.0}
    cache = TTLCache(ttl=10, max_entries=2, now=lambda: clock["t"])
    cache.set("a", 1)
    clock["t"] = 9.9
    assert cache.get("a") == 1
    clock["t"] = 10.0
    assert cache.get("a") is None

    clock["t"] = 0.0
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")  # a 를 최근 사용으로
    cache.set("c", 3)  # 상한 2 → 가장 오래 안 쓴 b 가 밀려난다
    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3
