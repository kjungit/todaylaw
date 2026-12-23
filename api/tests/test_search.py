"""검색 — 띄어쓰기 무시, 법령당 한 건, 정확히 일치 우선."""

from __future__ import annotations

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.ai.stub import PROMPT_VERSION as STUB_VERSION
from app.ai.stub import StubSummarizer
from app.db import get_session
from app.ingest.fixture import FixtureAssemblyClient, FixtureLawClient
from app.ingest.jobs import ai_summary, bill_sync, law_sync
from app.main import app

RANGES = ["20240301~20240331", "20260901~20260930"]


@pytest_asyncio.fixture
async def client(session, fixtures_dir):
    await law_sync(session, FixtureLawClient(fixtures_dir), RANGES)
    await bill_sync(session, FixtureAssemblyClient(fixtures_dir))
    await ai_summary(session, StubSummarizer(), prompt_version=STUB_VERSION, model="stub")

    async def _override():
        yield session

    app.dependency_overrides[get_session] = _override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def _search(client, q: str, **params) -> dict:
    resp = await client.get("/api/search", params={"q": q, **params})
    assert resp.status_code == 200
    return resp.json()


async def test_spacing_is_ignored_and_exact_match_first(client):
    body = await _search(client, "자동차 관리법")
    names = [x["fact"]["official_name"] for x in body["laws"]]
    assert names[0] == "자동차관리법"
    assert set(names) == {"자동차관리법", "자동차관리법 시행령", "자동차관리법 시행규칙"}
    assert body["law_total"] == 3
    assert any(b["fact"]["official_name"].startswith("자동차관리법") for b in body["bills"])


async def test_one_item_per_law(client):
    """자동차관리법은 2024-03 · 2026-09 두 버전이 있지만 결과는 한 건."""
    body = await _search(client, "자동차관리법")
    ids = [x["fact"]["law_id"] for x in body["laws"]]
    assert len(ids) == len(set(ids))


async def test_short_name_matches(client):
    body = await _search(client, "소상공인법")
    names = [x["fact"]["official_name"] for x in body["laws"]]
    assert names == ["소상공인 보호 및 지원에 관한 법률"]


async def test_like_wildcards_are_literal(client):
    body = await _search(client, "%")
    assert body["law_total"] == 0 and body["bill_total"] == 0


async def test_limit_keeps_total(client):
    body = await _search(client, "자동차", limit=1)
    assert len(body["laws"]) == 1 and body["law_total"] == 3


async def test_blank_query_is_empty(client):
    body = await _search(client, "   ")
    assert body == {"q": "", "law_total": 0, "bill_total": 0, "laws": [], "bills": []}


async def test_shorter_name_first_within_same_rank(client):
    body = await _search(client, "자동차")
    assert [x["fact"]["official_name"] for x in body["laws"]] == [
        "자동차관리법",
        "자동차관리법 시행령",
        "자동차관리법 시행규칙",
    ]


async def _set_keywords(session, name: str, keywords: str) -> None:
    """스텁 요약기는 키워드를 만들지 않아, 요약이 있는 법령을 이름으로 골라 직접 심는다."""
    result = await session.execute(
        text(
            "UPDATE ai_summaries SET keywords = :kw WHERE target_type = 'law' "
            "AND target_id = (SELECT law_id FROM laws WHERE name = :name)"
        ),
        {"kw": keywords, "name": name},
    )
    assert result.rowcount >= 1
    await session.flush()


async def test_keyword_finds_law_without_the_word_in_its_name(client, session):
    await _set_keywords(session, "주택임대차보호법", "전세사기,보증금반환")
    body = await _search(client, "전세사기")
    assert [x["fact"]["official_name"] for x in body["laws"]] == ["주택임대차보호법"]
    assert body["law_total"] == 1


async def test_short_keyword_query_matches(client, session):
    """두 글자 검색어는 trigram 인덱스를 못 타는 다른 경로다."""
    await _set_keywords(session, "주택임대차보호법", "전세사기,깡통")
    body = await _search(client, "깡통")
    assert "주택임대차보호법" in [x["fact"]["official_name"] for x in body["laws"]]


async def test_keyword_only_match_ranks_after_name_matches(client, session):
    await _set_keywords(session, "주택임대차보호법", "자동차,보증금반환")
    body = await _search(client, "자동차")
    names = [x["fact"]["official_name"] for x in body["laws"]]
    assert names == [
        "자동차관리법",
        "자동차관리법 시행령",
        "자동차관리법 시행규칙",
        "주택임대차보호법",
    ]
    assert body["law_total"] == 4
