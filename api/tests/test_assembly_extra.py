"""처리의안 · 본회의 표결 · 청원 수집."""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select

from app.ingest.fixture import FixtureAssemblyClient
from app.ingest.jobs import bill_processed, bill_sync, petition_sync, vote_sync
from app.models import Bill, BillStatusLog, BillVote, Member, Petition
from app.models.enums import BillStatus
from app.parsers.assembly import as_count, parse_member_votes, parse_petitions, parse_vote_totals


class _Counting(FixtureAssemblyClient):
    def __init__(self, fixtures_dir, fail: set[str] | None = None):
        super().__init__(fixtures_dir)
        self.calls: list[str] = []
        self.fail = fail or set()

    async def member_votes(self, bill_id: str):
        self.calls.append(f"member_votes:{bill_id}")
        if "member_votes" in self.fail:
            raise RuntimeError("접속 실패")
        return await super().member_votes(bill_id)

    async def petition_detail(self, ptt_id: str):
        self.calls.append(f"petition_detail:{ptt_id}")
        return await super().petition_detail(ptt_id)


async def _with_bills(session, fixtures_dir) -> _Counting:
    client = _Counting(fixtures_dir)
    await bill_sync(session, client)
    return client


def test_count_with_commas():
    assert as_count("50,170") == 50170
    assert as_count(299) == 299
    assert as_count(None) is None
    assert as_count("") is None


def test_parsers(fixtures_dir):
    import json

    def load(name):
        return json.loads((fixtures_dir / name).read_text(encoding="utf-8"))

    totals = parse_vote_totals(load("assembly_votes.json"))
    assert totals[0].bill_id == "PRC_A2B6C0D1E2F3"
    assert (totals[0].yes, totals[0].no, totals[0].abstain) == (3, 1, 1)
    assert totals[0].vote_date == date(2026, 9, 25)

    votes = parse_member_votes(load("assembly_member_votes.json"))
    assert {v.result for v in votes} == {1, 2, 3, 4}

    petitions = parse_petitions(load("assembly_petitions.json"))
    agree = {p.petition_id: p.agree_count for p in petitions}
    assert agree["PRC_P1A1A1A1A1A1"] == 50170
    assert agree["PRC_P2B2B2B2B2B2"] is None  # 의원소개청원은 동의 수가 없다


async def test_processed_updates_changed_bills_only(session, fixtures_dir):
    client = await _with_bills(session, fixtures_dir)
    logs_before = await session.scalar(select(func.count()).select_from(BillStatusLog))

    result = await bill_processed(session, client)
    assert result.fetched == 3
    # 주택임대차(계류 → 수정가결) 1건만 바뀐다. 자동차관리법 · 최저임금법은 이미 같은 상태.
    bill = await session.get(Bill, "PRC_A2B6C0D1E2F3")
    await session.refresh(bill)
    assert bill.status == BillStatus.passed
    assert bill.proc_date == date(2026, 9, 25)
    logs_after = await session.scalar(select(func.count()).select_from(BillStatusLog))
    assert logs_after == logs_before + 1

    again = await bill_processed(session, client)
    assert again.upserted == 0  # 바뀐 게 없으면 쓰지 않는다


async def test_processed_inserts_unknown_bill(session, fixtures_dir):
    """2주보다 전에 발의돼 아직 없는 의안이 처리되면 새로 넣는다."""
    result = await bill_processed(session, _Counting(fixtures_dir))
    assert result.upserted == 3
    assert result.notes[-1] == "상태 변경 0 · 새 의안 3"


async def test_vote_sync_totals_and_members(session, fixtures_dir):
    client = await _with_bills(session, fixtures_dir)
    await bill_processed(session, client)
    result = await vote_sync(session, client)

    # 의사일정 변경동의(PRC_ZZ9…)는 이 서비스의 의안이 아니라 담지 않는다
    assert result.fetched == 3
    assert result.upserted == 2
    assert await session.get(BillVote, "PRC_ZZ9ZZ9ZZ9ZZ9") is None

    vote = await session.get(BillVote, "PRC_A2B6C0D1E2F3")
    await session.refresh(vote)
    assert (vote.member_total, vote.vote_total, vote.yes, vote.no, vote.abstain) == (6, 5, 3, 1, 1)
    assert len(vote.member_ids) == len(vote.results) == len(vote.parties) == 6
    members = dict(
        (await session.execute(select(Member.id, Member.name))).tuples().all()
    )
    by_name = {members[mid]: res for mid, res in zip(vote.member_ids, vote.results, strict=True)}
    assert by_name == {
        "김가상": 1, "이가상": 2, "박가상": 1, "최가상": 1, "정가상": 4, "한가상": 3
    }
    # 의원은 두 의안에 다 나오지만 한 번만 쌓인다
    assert await session.scalar(select(func.count()).select_from(Member)) == 6

    client.calls.clear()
    await vote_sync(session, client)
    # 이미 받은 의안은 다시 부르지 않는다
    assert not [c for c in client.calls if c.startswith("member_votes")]


async def test_vote_sync_budget_and_strikes(session, fixtures_dir):
    client = await _with_bills(session, fixtures_dir)
    await bill_processed(session, client)
    await vote_sync(session, client, member_budget=1)
    filled = await session.scalar(
        select(func.count()).select_from(BillVote).where(BillVote.member_ids.is_not(None))
    )
    assert filled == 1
    # 가장 최근 표결부터 채운다
    assert client.calls == ["member_votes:PRC_A2B6C0D1E2F3"]

    broken = _Counting(fixtures_dir, fail={"member_votes"})
    result = await vote_sync(session, broken)
    assert result.failed == 1  # 남은 1건이 실패해도 잡은 끝까지 돈다
    assert result.notes[-1].endswith("남은 1")


async def test_petition_sync(session, fixtures_dir):
    client = _Counting(fixtures_dir)
    result = await petition_sync(session, client)
    assert result.upserted == 3

    rows = {p.petition_id: p for p in (await session.execute(select(Petition))).scalars()}
    assert rows["PRC_P1A1A1A1A1A1"].pending
    assert rows["PRC_P1A1A1A1A1A1"].committee == "법제사법위원회"
    assert rows["PRC_P1A1A1A1A1A1"].agree_count == 50170
    done = rows["PRC_P3C3C3C3C3C3"]
    assert not done.pending and done.detail_loaded
    assert done.committee_result == "본회의불부의"
    assert done.committee == "행정안전위원회"
    # 상세는 처리된 청원만 부른다
    assert client.calls == ["petition_detail:PRC_P3C3C3C3C3C3"]

    client.calls.clear()
    await petition_sync(session, client)
    assert client.calls == []  # 결과를 이미 받았다


# --- API -----------------------------------------------------------------------

import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.db import get_session  # noqa: E402
from app.main import app  # noqa: E402


@pytest_asyncio.fixture
async def api(session, fixtures_dir):
    client = await _with_bills(session, fixtures_dir)
    await bill_processed(session, client)
    await vote_sync(session, client)
    await petition_sync(session, client)

    async def _override():
        yield session

    app.dependency_overrides[get_session] = _override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def test_bill_detail_has_vote(api):
    body = (await api.get("/api/items/bill/PRC_A2B6C0D1E2F3")).json()
    vote = body["vote"]
    assert (vote["yes"], vote["no"], vote["abstain"], vote["absent"]) == (3, 1, 1, 1)
    assert len(vote["members"]) == 6
    assert {m["name"]: m["result"] for m in vote["members"]}["정가상"] == "absent"
    parties = {p["party"]: p for p in vote["parties"]}
    assert parties["더불어민주당"]["yes"] == 2
    assert parties["국민의힘"]["no"] == 1 and parties["국민의힘"]["absent"] == 1
    # 표결 기록이 없는 의안
    other = (await api.get("/api/items/bill/PRC_D5E9F3G4H6I7")).json()
    assert other["vote"] is None


async def test_passed_list(api):
    body = (await api.get("/api/bills/passed")).json()
    assert body["total"] == 2
    days = [g["date"] for g in body["groups"]]
    assert days == ["2026-09-25", "2026-03-12"]  # 처리일 최신순
    first = body["groups"][0]["items"][0]
    assert first["fact"]["bill_id"] == "PRC_A2B6C0D1E2F3"
    assert first["tally"]["yes"] == 3


async def test_petitions_api(api):
    pending = (await api.get("/api/petitions")).json()
    assert (pending["total"], pending["pending"], pending["done"]) == (2, 2, 1)
    assert pending["items"][0]["agree_count"] == 50170
    done = (await api.get("/api/petitions", params={"status": "done"})).json()
    assert done["items"][0]["result"] == "본회의불부의"
    assert (await api.get("/api/petitions", params={"status": "x"})).status_code == 422
