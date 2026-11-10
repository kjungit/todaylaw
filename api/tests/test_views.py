"""조회수 비콘(/api/views)과 많이 보는 법(/api/popular)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

import app.ratelimit as ratelimit
from app.db import get_session
from app.main import app
from app.models import Bill, Law, ViewCount
from app.models.enums import BillStatus, ItemType
from app.routers import views as views_router


@pytest_asyncio.fixture
async def client(session, monkeypatch):
    # 레이트리밋 창은 프로세스 전역이라 테스트 간에 새것으로 갈아 끼운다
    monkeypatch.setattr(ratelimit, "_hits", type(ratelimit._hits)(list))

    async def _override():
        yield session

    app.dependency_overrides[get_session] = _override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def _seed(session):
    session.add(Law(law_id="L1", name="도로교통법"))
    session.add(Law(law_id="L2", name="주택임대차보호법"))
    session.add(
        Bill(
            bill_id="B1",
            name="도로교통법 일부개정법률안",
            propose_date=date(2026, 10, 1),
            status=BillStatus.unknown,
        )
    )
    await session.commit()


async def test_view_upserts_into_daily_bucket(client, session):
    await _seed(session)
    for _ in range(2):
        res = await client.post("/api/views", json={"target_type": "law", "target_id": "L1"})
        assert res.status_code == 204

    rows = (await session.execute(select(ViewCount))).scalars().all()
    assert len(rows) == 1  # 같은 날은 한 행에 누적
    assert rows[0].count == 2
    assert rows[0].target_type == ItemType.law


async def test_view_ignores_unknown_target(client, session):
    res = await client.post("/api/views", json={"target_type": "law", "target_id": "NOPE"})
    assert res.status_code == 204  # 비콘이라 에러를 돌려줘도 쓸 곳이 없다
    assert (await session.execute(select(ViewCount))).scalars().all() == []


async def test_view_rate_limited_per_ip(client, session, monkeypatch):
    await _seed(session)
    monkeypatch.setattr(views_router, "_RATE_LIMIT", 3)
    for _ in range(3):
        assert (
            await client.post("/api/views", json={"target_type": "law", "target_id": "L1"})
        ).status_code == 204
    res = await client.post("/api/views", json={"target_type": "law", "target_id": "L1"})
    assert res.status_code == 429


async def test_view_rate_limit_keys_on_proxy_appended_ip(client, session, monkeypatch):
    # Cloud Run 은 실제 접속 IP 를 X-Forwarded-For 맨 뒤에 붙인다. 앞쪽 값은 클라이언트가 마음대로
    # 넣을 수 있으니, 그걸 바꿔 가며 보내도 같은 사람으로 묶여야 한다.
    await _seed(session)
    monkeypatch.setattr(views_router, "_RATE_LIMIT", 2)
    body = {"target_type": "law", "target_id": "L1"}
    for fake in ("1.1.1.1", "2.2.2.2"):
        res = await client.post(
            "/api/views", json=body, headers={"x-forwarded-for": f"{fake}, 203.0.113.9"}
        )
        assert res.status_code == 204
    res = await client.post(
        "/api/views", json=body, headers={"x-forwarded-for": "3.3.3.3, 203.0.113.9"}
    )
    assert res.status_code == 429
    # 진짜 다른 접속 IP 는 별도 한도
    res = await client.post(
        "/api/views", json=body, headers={"x-forwarded-for": "3.3.3.3, 198.51.100.7"}
    )
    assert res.status_code == 204


async def test_popular_ranks_by_recent_views(client, session):
    await _seed(session)
    today = date.today()
    session.add_all(
        [
            ViewCount(target_type=ItemType.law, target_id="L1", day=today, count=3),
            ViewCount(target_type=ItemType.law, target_id="L2", day=today, count=7),
            # 창(7일) 밖의 조회는 순위에 안 들어간다
            ViewCount(
                target_type=ItemType.law,
                target_id="L1",
                day=today - timedelta(days=30),
                count=100,
            ),
            ViewCount(target_type=ItemType.bill, target_id="B1", day=today, count=5),
        ]
    )
    await session.commit()

    res = await client.get("/api/popular", params={"days": 7, "limit": 5})
    assert res.status_code == 200
    body = res.json()
    assert [law["id"] for law in body["laws"]] == ["L2", "L1"]
    assert body["laws"][0] == {"id": "L2", "title": "주택임대차보호법", "views": 7}
    assert body["bills"] == [
        {"id": "B1", "title": "도로교통법 일부개정법률안", "views": 5}
    ]
