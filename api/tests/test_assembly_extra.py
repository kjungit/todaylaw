"""심사 경과 · 본회의 표결 · 입법예고 · 청원 수집."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import delete, func, select, update

from app.ai.stub import StubSummarizer
from app.ingest.fixture import FixtureAssemblyClient
from app.ingest.jobs import (
    ai_summary,
    bill_refresh,
    bill_sync,
    notice_sync,
    passage_sync,
    petition_sync,
    vote_sync,
)
from app.models import AISummary, Bill, BillStatusLog, BillVote, Member, Petition
from app.models.enums import BillStatus, ItemType
from app.parsers.assembly import (
    as_count,
    enacted_name,
    parse_member_votes,
    parse_passage,
    parse_petitions,
    parse_vote_totals,
)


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

    async def passage(self, bill_no: str):
        self.calls.append(f"passage:{bill_no}")
        if "passage" in self.fail:
            raise RuntimeError("접속 실패")
        return await super().passage(bill_no)


class _Later(_Counting):
    """며칠 뒤의 목록 — 주택임대차는 본회의를 통과했고, 정보공개법은 위원회에 상정됐다."""

    CHANGES = {
        "PRC_A2B6C0D1E2F3": {
            "PROC_RESULT_CD": "수정가결", "PROC_DT": "2026-09-25",
            "CMT_PRESENT_DT": "2026-09-23", "CMT_PROC_DT": "2026-09-23",
            "CMT_PROC_RESULT_CD": "수정가결", "LAW_SUBMIT_DT": "2026-09-23",
            "LAW_PRESENT_DT": "2026-09-24", "LAW_PROC_DT": "2026-09-24",
            "LAW_PROC_RESULT_CD": "원안가결",
        },
        "PRC_G8H2I6J7K9L0": {"CMT_PRESENT_DT": "2026-09-28"},
    }

    async def bills(self, p_index: int = 1, p_size: int = 100):
        payload = await super().bills(p_index, p_size)
        for block in next(iter(payload.values())):
            for row in block.get("row", []):
                row.update(self.CHANGES.get(row["BILL_ID"], {}))
        return payload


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


async def _bill(session, bill_id: str) -> Bill:
    bill = await session.get(Bill, bill_id)
    await session.refresh(bill)
    return bill


async def test_refresh_updates_changed_bills_only(session, fixtures_dir):
    """목록 전체를 받되 바뀐 의안만 쓴다. 상태가 바뀐 것만 이력을 남긴다."""
    client = await _with_bills(session, fixtures_dir)
    assert (await bill_refresh(session, client)).upserted == 0
    await notice_sync(session, client, today=date(2026, 9, 28))
    logs_before = await session.scalar(select(func.count()).select_from(BillStatusLog))

    result = await bill_refresh(session, _Later(fixtures_dir))
    assert (result.fetched, result.upserted) == (6, 2)
    assert result.notes[-1] == "상태 변경 1 · 단계만 변경 1 · 새 의안 0"

    passed = await _bill(session, "PRC_A2B6C0D1E2F3")
    assert passed.status == BillStatus.passed
    assert passed.proc_date == date(2026, 9, 25)
    assert (passed.committee_result, passed.law_result) == ("수정가결", "원안가결")
    assert passed.law_proc_date == date(2026, 9, 24)

    moved = await _bill(session, "PRC_G8H2I6J7K9L0")
    assert moved.status == BillStatus.in_committee
    assert moved.committee_present_date == date(2026, 9, 28)
    # 다른 API 에서 온 값은 건드리지 않는다
    assert moved.notice_end_date == date(2026, 10, 5)
    assert moved.proposal_reason

    logs_after = await session.scalar(select(func.count()).select_from(BillStatusLog))
    assert logs_after == logs_before + 1
    assert (await bill_refresh(session, _Later(fixtures_dir))).upserted == 0


async def test_refresh_inserts_unknown_bill(session, fixtures_dir):
    result = await bill_refresh(session, _Counting(fixtures_dir))
    assert result.upserted == 6
    assert result.notes[-1] == "상태 변경 0 · 단계만 변경 0 · 새 의안 6"


async def test_passage_sync(session, fixtures_dir):
    client = _Later(fixtures_dir)
    await bill_refresh(session, client)
    result = await passage_sync(session, client)
    # 통과한 의안만, 최근 처리분부터
    assert client.calls == ["passage:2204871", "passage:2203115"]
    assert (result.fetched, result.upserted, result.failed) == (2, 2, 0)
    assert result.notes[-1] == "공포 +1 · 재표결 부결 +1 · 공포 기록 없음 0"

    law = await _bill(session, "PRC_C4D8E2F3G5H6")
    assert law.gov_transfer_date == date(2025, 12, 26)
    assert (law.promulgation_date, law.promulgation_no) == (date(2026, 1, 14), "20702")
    assert law.revote_date is None

    # 목록은 계속 '수정가결'이라고 하지만 다시 표결해 부결됐다. ALLBILL 의 의안 ID 는 달라도 된다.
    vetoed = await _bill(session, "PRC_A2B6C0D1E2F3")
    assert (vetoed.revote_date, vetoed.revote_result) == (date(2026, 10, 20), "부결")
    assert vetoed.raw_proc_result == "수정가결"
    assert vetoed.gov_transfer_date == date(2026, 10, 2)  # 첫 표결 줄에만 있다

    # 끝난 의안은 다시 부르지 않고, 목록 갱신이 지우지도 않는다
    client.calls.clear()
    assert (await bill_refresh(session, client)).upserted == 0
    await passage_sync(session, client)
    assert client.calls == []


async def test_passage_sync_repairs_missing_transfer_date(session, fixtures_dir):
    """재의 줄만 읽던 때 저장한 의안은 정부 이송일이 비어 있다 — 한 번 더 불러 채운다."""
    client = _Later(fixtures_dir)
    await bill_refresh(session, client)
    await passage_sync(session, client)
    vetoed = await _bill(session, "PRC_A2B6C0D1E2F3")
    vetoed.gov_transfer_date = None
    await session.flush()
    client.calls.clear()
    result = await passage_sync(session, client)
    assert client.calls == ["passage:2204871"]
    assert result.upserted == 1
    await session.refresh(vetoed)
    assert vetoed.gov_transfer_date == date(2026, 10, 2)
    assert vetoed.revote_result == "부결"


def _passage(*rows: dict) -> dict:
    head = [{"list_total_count": len(rows)}, {"RESULT": {"CODE": "INFO-000", "MESSAGE": "정상"}}]
    return {"ALLBILL": [{"head": head}, {"row": list(rows)}]}


@pytest.mark.parametrize("flip", [False, True])
def test_parse_passage_reads_both_rows(flip):
    first = {"RGS_RSLN_DT": "2024-07-29", "RGS_CONF_RSLT": "원안가결", "GVRN_TRSF_DT": "2024-07-30"}

    def parse(second: dict):
        return parse_passage(_passage(*([second, first] if flip else [first, second])))

    failed = parse({"RGS_RSLN_DT": "2024-09-26", "RGS_CONF_RSLT": "부결", "GVRN_TRSF_DT": None})
    assert (failed.plenary_date, failed.plenary_result) == (date(2024, 9, 26), "부결")
    assert failed.gov_transfer_date == date(2024, 7, 30)
    assert failed.promulgation_date is None

    # 재의 요구만 하고 아직 표결하지 않았다 — 첫 표결이 마지막이다
    waiting = parse({"RGS_RSLN_DT": None, "RGS_CONF_RSLT": None, "GVRN_TRSF_DT": None})
    assert (waiting.plenary_date, waiting.plenary_result) == (date(2024, 7, 29), "원안가결")

    # 다시 통과해 공포됐다
    again = parse(
        {
            "RGS_RSLN_DT": "2024-09-26", "RGS_CONF_RSLT": "원안가결", "GVRN_TRSF_DT": "2024-09-27",
            "PROM_DT": "2024-10-02", "PROM_NO": "20500", "PROM_LAW_NM": "가상법",
        }
    )
    assert again.plenary_date == date(2024, 9, 26)
    assert again.gov_transfer_date == date(2024, 9, 27)
    assert (again.promulgation_date, again.promulgation_no) == (date(2024, 10, 2), "20500")


async def test_passage_sync_stops_when_api_is_down(session, fixtures_dir):
    await bill_refresh(session, _Later(fixtures_dir))
    for i in range(6):
        session.add(
            Bill(
                bill_id=f"PRC_DOWN{i}", bill_no=f"99{i}", name="가상법안",
                propose_date=date(2026, 9, 1), proc_date=date(2026, 9, 2), status=BillStatus.passed,
            )
        )
    await session.flush()
    broken = _Later(fixtures_dir, fail={"passage"})
    result = await passage_sync(session, broken)
    assert len(broken.calls) == result.failed == 4  # 첫 묶음에서 멈춘다
    assert "연속 실패" in result.notes[0]


def test_enacted_name():
    assert enacted_name("간호법안(대안)") == "간호법"
    assert enacted_name("푸드테크산업 육성에 관한 법률안(대안)") == "푸드테크산업 육성에 관한 법률"
    assert enacted_name("자동차관리법 일부개정법률안(대안)") == "자동차관리법"


async def test_vote_sync_totals_and_members(session, fixtures_dir):
    client = await _with_bills(session, fixtures_dir)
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


async def test_newly_voted_old_bill_gets_reason_and_summary(session, fixtures_dir, monkeypatch):
    """오래전에 발의돼 이제 표결된 법안 — 제안이유를 받아 요약까지 된다. 그 전 표결분은 그대로."""
    monkeypatch.setattr("app.ingest.jobs.VOTE_SUMMARY_SINCE", date(2026, 9, 1))
    client = _Counting(fixtures_dir)
    await bill_sync(session, client)
    await session.execute(update(Bill).values(proposal_reason=None))
    await session.commit()
    result = await vote_sync(session, client)
    assert "표결 법안 제안이유 +1" in result.notes
    voted = await _bill(session, "PRC_A2B6C0D1E2F3")  # 2026-09-25 표결
    before = await _bill(session, "PRC_C4D8E2F3G5H6")  # 2026-03-12 표결
    assert voted.proposal_reason and before.proposal_reason is None

    async def summarize() -> list[str]:
        await ai_summary(
            session, StubSummarizer(), prompt_version="v", model="stub", bill_since=date(2027, 1, 1)
        )
        return list(
            await session.scalars(
                select(AISummary.target_id).where(AISummary.target_type == ItemType.bill)
            )
        )

    assert await summarize() == ["PRC_A2B6C0D1E2F3"]
    # 기준일 전에 표결했으면 요약하지 않는다
    await session.execute(delete(AISummary))
    monkeypatch.setattr("app.ingest.jobs.VOTE_SUMMARY_SINCE", date(2026, 9, 26))
    assert await summarize() == []


async def test_vote_sync_budget_and_strikes(session, fixtures_dir):
    client = await _with_bills(session, fixtures_dir)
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


async def _ends(session) -> dict[str, date]:
    rows = await session.execute(
        select(Bill.bill_id, Bill.notice_end_date).where(Bill.notice_end_date.is_not(None))
    )
    return dict(rows.tuples().all())


async def test_notice_sync(session, fixtures_dir):
    client = await _with_bills(session, fixtures_dir)
    today = date(2026, 9, 28)
    result = await notice_sync(session, client, today=today)
    # 목록 3건 중 1건은 이 서비스에 없는 의안
    assert (result.fetched, result.upserted) == (3, 2)
    both = {"PRC_G8H2I6J7K9L0": date(2026, 10, 5), "PRC_D5E9F3G4H6I7": date(2026, 9, 30)}
    assert await _ends(session) == both

    assert (await notice_sync(session, client, today=today)).upserted == 0

    # 의안 수집이 다시 돌아도 마감일은 남는다
    await bill_sync(session, client)
    assert await _ends(session) == both


async def test_notice_sync_clears_only_withdrawn(session, fixtures_dir):
    """마감 전에 목록에서 사라지면 지우고, 마감이 지나 빠진 것은 남긴다. 빈 목록은 믿지 않는다."""
    client = await _with_bills(session, fixtures_dir)
    await notice_sync(session, client, today=date(2026, 9, 28))

    class Only(_Counting):
        rows: list = []

        async def notices(self, p_index: int = 1, p_size: int = 1000):
            payload = await super().notices(p_index, p_size)
            body = next(iter(payload.values()))
            if p_index == 1:
                body[1]["row"] = [r for r in body[1]["row"] if r["BILL_ID"] in self.rows]
            return payload

    only = Only(fixtures_dir)
    await notice_sync(session, only, today=date(2026, 9, 28))
    assert len(await _ends(session)) == 2  # 빈 목록

    only.rows = ["PRC_N0N0N0N0N0N0"]
    await notice_sync(session, only, today=date(2026, 10, 1))
    # 9월 30일 마감분은 지났으니 남고, 10월 5일 마감분은 철회로 본다
    assert await _ends(session) == {"PRC_D5E9F3G4H6I7": date(2026, 9, 30)}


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
    await _with_bills(session, fixtures_dir)
    client = _Later(fixtures_dir)
    await bill_refresh(session, client)
    await notice_sync(session, client, today=date(2026, 9, 28))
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
    assert days == ["2026-09-25", "2025-12-10"]  # 처리일 최신순
    first = body["groups"][0]["items"][0]
    assert first["fact"]["bill_id"] == "PRC_A2B6C0D1E2F3"
    assert first["tally"]["yes"] == 3


async def test_bill_progress_and_revote(api, session, fixtures_dir):
    from app.ingest.fixture import FixtureLawClient
    from app.ingest.jobs import law_sync, month_range

    await law_sync(session, FixtureLawClient(fixtures_dir), [month_range(2026, 9)])
    await passage_sync(session, _Later(fixtures_dir))

    law = (await api.get("/api/items/bill/PRC_C4D8E2F3G5H6")).json()
    p = law["progress"]
    assert (p["committee_date"], p["law_submit_date"]) == ("2025-11-06", "2025-11-21")
    assert (p["promulgation_date"], p["promulgation_no"]) == ("2026-01-14", "20702")
    assert (p["law_id"], p["effective_date"]) == ("901766", "2026-09-21")
    assert p["law_url"].endswith("/(20702,20260114)")

    # 다시 표결해 부결된 법안은 통과 목록에서 빠지고 '부결'로 나온다
    vetoed = (await api.get("/api/items/bill/PRC_A2B6C0D1E2F3")).json()
    assert vetoed["fact"]["status"] == "rejected"
    assert vetoed["fact"]["raw_proc_result"] == "수정가결"
    assert vetoed["progress"]["revote_date"] == "2026-10-20"
    assert vetoed["progress"]["law_url"] is None
    assert (await api.get("/api/bills/passed")).json()["total"] == 1


async def test_notices_api(api, monkeypatch):
    monkeypatch.setattr("app.routers.bills.today_kst", lambda: date(2026, 9, 30))
    body = (await api.get("/api/bills/notices")).json()
    assert body["total"] == 2
    # 마감이 가까운 날 먼저, 마감 당일도 포함
    assert [(g["date"], g["count"]) for g in body["groups"]] == [
        ("2026-09-30", 1), ("2026-10-05", 1)
    ]
    page = (await api.get("/api/bills/notices", params={"offset": 1, "limit": 1})).json()
    assert page["total"] == 2 and [g["date"] for g in page["groups"]] == ["2026-10-05"]

    monkeypatch.setattr("app.routers.bills.today_kst", lambda: date(2026, 10, 1))
    assert (await api.get("/api/bills/notices")).json()["total"] == 1
    # 마감이 지나도 상세에는 마감일이 남는다
    detail = (await api.get("/api/items/bill/PRC_D5E9F3G4H6I7")).json()
    assert detail["fact"]["notice_end_date"] == "2026-09-30"


async def test_petitions_api(api):
    pending = (await api.get("/api/petitions")).json()
    assert (pending["total"], pending["pending"], pending["done"]) == (2, 2, 1)
    assert pending["items"][0]["agree_count"] == 50170
    done = (await api.get("/api/petitions", params={"status": "done"})).json()
    assert done["items"][0]["result"] == "본회의불부의"
    assert (await api.get("/api/petitions", params={"status": "x"})).status_code == 422
