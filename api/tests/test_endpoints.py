"""엔드포인트. 특히 `ai` 가 null 인 케이스와 사실/AI 분리를 확인한다."""

from __future__ import annotations

from datetime import date, timedelta

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.ai.stub import PROMPT_VERSION as STUB_VERSION
from app.ai.stub import StubSummarizer
from app.clock import today_kst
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
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def test_effective_range(client):
    resp = await client.get(
        "/api/laws/effective", params={"from": "2026-09-01", "to": "2026-09-30"}
    )
    assert resp.status_code == 200
    names = [x["fact"]["official_name"] for x in resp.json()]
    assert "자동차관리법" in names
    assert len(names) == 8  # 2026-09 시행 8건 (개인정보 보호법·시행령은 10월)


async def test_fact_and_ai_are_separated(client):
    resp = await client.get("/api/items/law/901766")
    body = resp.json()
    assert set(body) >= {"fact", "ai", "diff", "reactions"}
    # 사실 필드는 fact 에만
    assert "effective_date" in body["fact"]
    assert "effective_date" not in body["ai"]
    # AI 필드는 ai 에만
    assert "easy_name" in body["ai"]
    assert "easy_name" not in body["fact"]


async def test_ai_is_null_without_material(client):
    """제안이유가 없는 법안 → ai=null. 프론트는 정식명칭만 노출하고 면책 문구도 안 붙인다."""
    resp = await client.get("/api/items/bill/PRC_D5E9F3G4H6I7")
    body = resp.json()
    assert body["ai"] is None
    assert body["fact"]["official_name"] == "아동복지법 일부개정법률안"


async def test_source_url_has_no_auth_key(client):
    resp = await client.get(
        "/api/laws/effective", params={"from": "2026-09-01", "to": "2026-09-30"}
    )
    for item in resp.json():
        assert "OC=" not in (item["fact"]["source_url"] or "")


async def test_diff_from_old_and_new_api(client):
    """신구법 API 비교표. diff_source='api' 면 프론트가 '법제처 자동생성·참고용' 고지를 붙인다."""
    body = (await client.get("/api/items/law/901766")).json()
    assert body["diff_source"] == "api"
    rows = {d["article_label"]: d for d in body["diff"]}
    assert rows["제43조제2항"]["change_type"] == "amend"
    assert rows["제43조의2"]["change_type"] == "insert"
    assert rows["제43조의2"]["before"] is None
    assert body["raw_clauses"] == []
    assert "articles" not in body, "전체 조문은 내려주지 않는다"


async def test_raw_fallback_without_old_and_new(client):
    """신구법 데이터가 없으면 비교표 대신 개정문 원문이 내려간다(폴백은 정상 경로)."""
    body = (await client.get("/api/items/law/901900")).json()  # 최저임금법 — 신구법 목록에 없음
    assert body["diff_source"] == "raw"
    assert body["diff"] == []
    assert body["raw_clauses"]


async def test_related_laws_are_bidirectional(client):
    """법률 ↔ 시행령은 각자 다른 날 시행된다. 상세에서 서로를 가리킨다."""
    parent = (await client.get("/api/items/law/901766")).json()
    children = parent["related"]["children"]
    # 시행일 순: 같은 날(9/21) 시행규칙 → 2주 뒤(10/15) 시행령
    assert [(c["law_id"], c["relation"], c["effective_date"]) for c in children] == [
        ("905766", "enforcement_rule", "2026-09-21"),
        ("904766", "enforcement_decree", "2026-10-15"),
    ]
    child = (await client.get("/api/items/law/904766")).json()
    assert [p["law_id"] for p in child["related"]["parents"]] == ["901766"]
    assert child["related"]["children"] == []


async def test_law_detail_has_history(client):
    """개정 이력 — 같은 법령의 버전을 최신순으로."""
    body = (await client.get("/api/items/law/901766")).json()
    history = body["history"]
    assert [h["effective_date"] for h in history] == ["2026-09-21", "2024-03-01"]
    assert [h["is_current"] for h in history] == [True, False]


async def test_day_folds_same_day_subordinates_and_org_rules(client):
    """9/21: 자동차관리법(법률)만 노출, 같은 날 시행규칙과 직제 규정은 접힌다."""
    body = (await client.get("/api/laws/day", params={"date": "2026-09-21"})).json()
    assert body["total"] == 3
    assert [p["item"]["fact"]["law_id"] for p in body["posts"]] == ["901766"]
    child = body["posts"][0]["children"][0]
    assert (child["fact"]["law_id"], child["parent"]["law_id"]) == ("905766", "901766")
    org = next(b for b in body["bundles"] if b["kind"] == "organization")
    assert [i["fact"]["law_id"] for i in org["items"]] == ["906100"] and org["count"] == 1
    assert "main" not in body and "folded" not in body  # 같은 항목을 두 벌 싣지 않는다


async def test_day_keeps_subordinate_when_parent_is_another_day(client):
    """시행령(10/15)은 모법(9/21)과 날짜가 달라 접지 않고, 모법 한 줄을 달고 노출된다."""
    body = (await client.get("/api/laws/day", params={"date": "2026-10-15"})).json()
    assert [p["item"]["fact"]["law_id"] for p in body["posts"]] == ["904766"]
    parent = body["posts"][0]["item"]["parent"]
    assert (parent["law_id"], parent["effective_date"]) == ("901766", "2026-09-21")
    assert body["posts"][0]["children"] == [] and body["bundles"] == []


async def test_shortcuts_today_3_7_days(client):
    body = (await client.get("/api/laws/shortcuts", params={"date": "2026-09-18"})).json()
    assert [(s["offset"], s["date"], s["count"]) for s in body] == [
        (0, "2026-09-18", 0),
        (3, "2026-09-21", 3),
        (7, "2026-09-25", 1),
    ]


async def test_calendar_counts(client):
    resp = await client.get("/api/calendar", params={"year": 2026, "month": 9})
    body = resp.json()
    assert body["total"] == 8
    assert {"date": "2026-09-01", "count": 3} in body["days"]
    assert {"date": "2026-09-21", "count": 3} in body["days"]


async def test_grouped_by_date(client):
    resp = await client.get("/api/laws/effective/grouped", params={"period": "month"})
    assert resp.status_code == 200
    for group in resp.json():
        assert group["count"] == len(group["items"])


async def test_departments(client):
    resp = await client.get("/api/laws/departments")
    depts = {d["dept_name"] for d in resp.json()}
    assert {"국토교통부", "법무부", "고용노동부"} <= depts


async def test_department_summary(client):
    resp = await client.get("/api/laws/departments/summary?date=2026-09-21")
    assert resp.status_code == 200
    rows = resp.json()
    assert rows and all(r["dept_code"] and "," not in r["dept_code"] for r in rows)
    counts = [r["month_count"] for r in rows]
    assert counts == sorted(counts, reverse=True)
    names = [r["dept_name"] for r in rows]
    assert len(names) == len(set(names))  # 공동 소관 코드·이름을 자리로 짝지으면 중복이 생긴다
    molit = next(r for r in rows if r["dept_name"] == "국토교통부")
    assert molit["recent"]["effective_date"] <= "2026-09-21"


async def test_bill_and_law_are_linked_by_name(client):
    """의안명 '자동차관리법 일부개정법률안' ↔ 법령 '자동차관리법' (양방향)."""
    bill = (await client.get("/api/items/bill/PRC_C4D8E2F3G5H6")).json()
    assert bill["target"] == {"name": "자동차관리법", "kind": "일부개정", "law_id": "901766"}

    law = (await client.get("/api/items/law/901766")).json()
    assert law["bill_count"] >= 1
    assert "PRC_C4D8E2F3G5H6" in {b["fact"]["bill_id"] for b in law["bills"]}


async def test_bill_latest_day(client):
    """픽스처 의안은 과거 날짜 — '오늘'이 비어도 최근 발의일 목록은 나온다."""
    body = (await client.get("/api/bills/latest")).json()
    assert body is not None and body["count"] == len(body["items"]) > 0
    assert all(i["fact"]["propose_date"] == body["date"] for i in body["items"])
    counts = (await client.get("/api/bills/counts")).json()
    assert (counts["latest_date"], counts["latest_count"]) == (body["date"], body["count"])


async def test_bill_counts(client):
    body = (await client.get("/api/bills/counts")).json()
    assert {"today", "week", "month"} <= set(body)
    assert 0 <= body["today"] <= body["week"] or body["today"] <= body["month"]


async def test_bill_week_and_month_follow_latest_propose_date(client, monkeypatch):
    """발의분은 다음 날 들어온다.

    월요일 · 1일에도 '이번 주 · 이번 달'이 비지 않게 최근 발의일 기준으로 센다.
    """
    from datetime import date

    import app.routers.bills as bills_router

    latest = (await client.get("/api/bills/latest")).json()["date"]
    # 최근 발의일보다 몇 주 뒤의 월요일 — 오늘 기준이면 이번 주 · 이번 달이 0건이다
    monkeypatch.setattr(bills_router, "today_kst", lambda: date(2026, 12, 7))
    counts = (await client.get("/api/bills/counts")).json()
    assert counts["latest_date"] == latest and counts["today"] == 0
    assert counts["week"] >= counts["latest_count"] > 0 and counts["month"] >= counts["week"]
    week = (await client.get("/api/bills/grouped", params={"period": "week"})).json()
    month = (await client.get("/api/bills/grouped", params={"period": "month"})).json()
    assert week[0]["date"] == latest and sum(g["count"] for g in week) == counts["week"]
    assert sum(g["count"] for g in month) == counts["month"]
    assert len((await client.get("/api/bills", params={"period": "week"})).json()) == counts["week"]


async def test_bill_detail_has_proposers(client):
    resp = await client.get("/api/items/bill/PRC_A2B6C0D1E2F3")
    body = resp.json()
    assert body["proposers"][0]["is_primary"] is True
    assert body["proposers"][0]["member_name"] == "홍길동"
    assert body["fact"]["status"] == "in_legislation"  # 법사위 회부됨
    assert body["progress"]["committee_date"] == "2026-09-22"
    assert body["progress"]["law_submit_date"] == "2026-09-25"
    assert body["fact"]["proposer"] == "홍길동의원 등 12인"
    assert body["proposal_reason"].startswith("현행법은")  # 제목 '제안이유 및 주요내용' 은 뗀다


async def test_alternative_status_is_distinct(client):
    """'대안반영폐기'는 폐기와 구분되어야 한다 — 실패가 아니라 흡수다."""
    resp = await client.get("/api/items/bill/PRC_B3C7D1E2F4G5")
    assert resp.json()["fact"]["status"] == "alternative"
    assert resp.json()["fact"]["raw_proc_result"] == "대안반영폐기"


async def test_reaction_requires_auth(client):
    resp = await client.post(
        "/api/reactions", json={"target_type": "law", "target_id": "901766", "reaction": 1}
    )
    assert resp.status_code == 401


async def test_reaction_rejects_unknown_target(client):
    # 없는 대상에 반응을 받으면 쓰레기 행·집계가 남는다
    resp = await client.post(
        "/api/reactions",
        json={"target_type": "law", "target_id": "NOPE", "reaction": 1},
        headers={"X-Dev-User": "tester"},
    )
    assert resp.status_code == 404


async def test_reaction_one_vote_per_user(client):
    payload = {"target_type": "law", "target_id": "901766", "reaction": 1}
    headers = {"X-Dev-User": "tester"}
    first = await client.post("/api/reactions", json=payload, headers=headers)
    second = await client.post("/api/reactions", json=payload, headers=headers)
    assert first.json()["counts"] == {"likes": 1, "dislikes": 0}
    assert second.json()["counts"] == {"likes": 1, "dislikes": 0}

    # 의견 변경
    flipped = await client.post(
        "/api/reactions", json={**payload, "reaction": -1}, headers=headers
    )
    assert flipped.json()["counts"] == {"likes": 0, "dislikes": 1}

    # 취소
    cancelled = await client.post(
        "/api/reactions", json={**payload, "reaction": 0}, headers=headers
    )
    assert cancelled.json()["counts"] == {"likes": 0, "dislikes": 0}
    assert cancelled.json()["my_reaction"] is None


async def test_sync_health_reports_last_run(client):
    body = (await client.get("/api/health/sync")).json()
    assert body["data_source"] == "fixture"
    assert {r["job_name"] for r in body["runs"]} == {"law_sync", "bill_sync", "ai_summary"}
    assert body["stale"] is False


async def test_next_effective_day_for_empty_state(client):
    """빈 화면에서 '다음 시행일은 ○월 ○일입니다'를 보여주기 위한 값."""
    body = (await client.get("/api/calendar/next-effective")).json()
    if body is not None:
        assert date.fromisoformat(body["date"]) > today_kst()

    # 날짜별 화면의 빈 날: 그 날짜 다음 시행일 (픽스처는 2026-09 에 몰려 있다)
    body = (await client.get("/api/calendar/next-effective?after=2026-09-01")).json()
    assert body is not None and body["date"] > "2026-09-01"


async def test_unknown_id_is_404(client):
    assert (await client.get("/api/items/law/999999")).status_code == 404
    assert (await client.get("/api/items/bill/NOPE")).status_code == 404


async def test_day_list_is_not_truncated(client, session):
    """하루 수백 건이 몰리는 날(실측 2026-10-02 379건)도 목록과 건수가 일치해야 한다."""
    from app.models import Law, LawVersion

    day = date(2026, 11, 2)
    for n in range(250):
        law_id = f"95{n:04d}"
        session.add(Law(law_id=law_id, name=f"정비 대상 법률 {n:03d}", law_type="법률"))
        session.add(LawVersion(law_id=law_id, effective_date=day))
    await session.flush()

    body = (await client.get("/api/laws/day", params={"date": day.isoformat()})).json()
    assert body["total"] == 250
    assert len(body["posts"]) + sum(len(b["items"]) for b in body["bundles"]) == 250
    limited = (
        await client.get("/api/laws/day", params={"date": day.isoformat(), "limit": 5})
    ).json()
    assert limited["total"] == 250 and len(limited["posts"]) == 5
    shortcut = (await client.get("/api/laws/shortcuts", params={"date": day.isoformat()})).json()
    assert shortcut[0]["count"] == body["total"]


async def test_dept_filter_matches_joint_ministries(client, session):
    from app.models import Law, LawVersion

    session.add(Law(law_id="959999", name="공동 소관 시행령", dept_code="1290000,1613000"))
    session.add(LawVersion(law_id="959999", effective_date=date(2026, 9, 21)))
    await session.flush()
    body = (
        await client.get("/api/laws/day", params={"date": "2026-09-21", "dept": "1613000"})
    ).json()
    ids = {p["item"]["fact"]["law_id"] for p in body["posts"]} | {
        c["fact"]["law_id"] for p in body["posts"] for c in p["children"]
    }
    assert "959999" in ids


async def test_range_is_bounded(client):
    params = {"from": "2026-01-01", "to": "2026-12-31"}
    resp = await client.get("/api/laws/effective", params=params)
    assert resp.status_code == 400


async def test_day_feed_shape(client):
    body = (await client.get("/api/laws/day", params={"date": "2026-09-21"})).json()
    posts = {p["item"]["fact"]["law_id"]: p for p in body["posts"]}
    parent = posts["901766"]
    assert [c["fact"]["law_id"] for c in parent["children"]] == ["905766"]
    change = parent["item"]["change"]
    assert change["count"] >= 1 and change["source"] == "api"
    assert change["preview"]["after"]
    assert any(b["kind"] == "organization" for b in body["bundles"])


async def test_bill_feed_lead(client):
    bills = (await client.get("/api/bills/grouped", params={"period": "month"})).json()
    items = [i for g in bills for i in g["items"]]
    by_id = {i["fact"]["bill_id"]: i for i in items}
    if "PRC_A2B6C0D1E2F3" in by_id:  # 픽스처 날짜가 이번 달일 때만
        lead = by_id["PRC_A2B6C0D1E2F3"]["lead"]
        assert lead == {"name": "홍길동", "party": "가나당", "count": 3}


async def test_lists_carry_brief_ai_and_detail_carries_summary(client):
    """해설 본문(summary)은 상세에만 — 목록에 실으면 하루 수백 건인 날 응답이 MB 단위가 된다."""
    day = (await client.get("/api/laws/day", params={"date": "2026-09-21"})).json()
    listed = day["posts"][0]["item"]["ai"]
    assert listed["easy_name"] and "summary" not in listed
    bills = (await client.get("/api/bills", params={"period": "month"})).json()
    assert all("summary" not in (b["ai"] or {}) for b in bills)
    detail = (await client.get("/api/items/law/901766")).json()
    assert detail["ai"]["summary"]


async def test_upcoming_days_give_headline_only(client):
    body = (await client.get("/api/calendar/upcoming", params={"after": "2026-09-01"})).json()
    assert [d["date"] for d in body][:2] == ["2026-09-21", "2026-09-25"]
    first = body[0]
    # 그날 피드 첫 게시물과 같다 — 하위법령 · 직제가 아니라 자동차관리법
    assert (first["count"], first["law_id"]) == (3, "901766")
    assert first["title"]
    assert len(body) <= 4


async def test_grouped_per_day_trims_items_but_keeps_count(client, session):
    from app.models import Law, LawVersion

    day = date(2026, 11, 2)
    for n in range(7):
        session.add(Law(law_id=f"97{n:04d}", name=f"가 시행령 {n}", law_type="대통령령"))
        session.add(LawVersion(law_id=f"97{n:04d}", effective_date=day))
    session.add(Law(law_id="979999", name="하 법률", law_type="법률"))
    session.add(LawVersion(law_id="979999", effective_date=day))
    await session.flush()
    params = {"from": "2026-11-01", "to": "2026-11-30", "per_day": 3}
    groups = (await client.get("/api/laws/effective/grouped", params=params)).json()
    group = next(g for g in groups if g["date"] == day.isoformat())
    assert group["count"] == 8 and len(group["items"]) == 3
    assert group["items"][0]["fact"]["law_type"] == "법률"  # 법률 먼저


async def test_sitemap_lists_each_law_once(client, session):
    from app.models import LawVersion

    today = today_kst()
    # 같은 법령의 버전 두 개가 기간 안에 — 주소는 한 번만
    session.add(LawVersion(law_id="901766", effective_date=today + timedelta(days=3)))
    session.add(LawVersion(law_id="901766", effective_date=today + timedelta(days=30)))
    await session.flush()
    body = (await client.get("/api/sitemap")).json()
    ids = [law["law_id"] for law in body["laws"]]
    assert ids.count("901766") == 1
    entry = next(law for law in body["laws"] if law["law_id"] == "901766")
    assert entry["effective_date"] == (today + timedelta(days=30)).isoformat()
    assert len(body["dates"]) == len(set(body["dates"]))
    assert all("," not in code for code in body["depts"])


async def test_sitemap_depts_match_dept_pages(client):
    """사이트맵의 부처는 화면(/dept/{code})이 있는 것만 — 기간을 넓혀도 부처 목록과 같다."""
    depts = (await client.get("/api/laws/departments/summary")).json()
    body = (await client.get("/api/sitemap")).json()
    assert set(body["depts"]) == {d["dept_code"] for d in depts}


async def test_law_detail_picks_version_by_date(client):
    """?on= 이면 그날 시행 버전 — 날짜 화면에서 누른 카드는 그날 바뀐 내용을 보여야 한다."""
    old = (await client.get("/api/items/law/901766", params={"on": "2024-03-01"})).json()
    assert (old["fact"]["effective_date"], old["fact"]["is_current"]) == ("2024-03-01", False)
    current = (await client.get("/api/items/law/901766")).json()
    fact = current["fact"]
    assert (fact["effective_date"], fact["is_current"]) == ("2026-09-21", True)
    # 없는 날짜면 현행으로
    missing = (await client.get("/api/items/law/901766", params={"on": "2020-01-01"})).json()
    assert missing["fact"]["effective_date"] == "2026-09-21"


async def test_law_detail_diff_is_paged(client):
    full = (await client.get("/api/items/law/901766")).json()
    assert full["diff_count"] == len(full["diff"]) == 3
    first = (await client.get("/api/items/law/901766", params={"diff_limit": 1})).json()
    assert len(first["diff"]) == 1 and first["diff_count"] == 3
    last = (
        await client.get("/api/items/law/901766", params={"diff_offset": 2, "diff_limit": 5})
    ).json()
    assert [d["article_label"] for d in last["diff"]] == [full["diff"][2]["article_label"]]


async def test_bills_grouped_and_latest_are_paged(client):
    whole = (await client.get("/api/bills", params={"from": "2026-01-01", "to": "2026-03-31"}))
    assert whole.status_code == 200
    latest = (await client.get("/api/bills/latest")).json()
    total = latest["count"]
    one = (await client.get("/api/bills/latest", params={"limit": 1})).json()
    assert len(one["items"]) == 1 and one["count"] == total  # 잘라도 그날 전체 건수
    if total > 1:
        second = (await client.get("/api/bills/latest", params={"offset": 1, "limit": 1})).json()
        assert second["items"][0]["fact"]["bill_id"] != one["items"][0]["fact"]["bill_id"]


async def test_search_offset_pages_without_overlap(client):
    first = (await client.get("/api/search", params={"q": "법", "limit": 2})).json()
    second = (await client.get("/api/search", params={"q": "법", "limit": 2, "offset": 2})).json()
    ids = lambda body: [i["fact"]["law_id"] for i in body["laws"]]  # noqa: E731
    assert first["law_total"] == second["law_total"]
    assert not set(ids(first)) & set(ids(second))


async def test_reactions_disabled_returns_403(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "reactions_enabled", False)
    resp = await client.post(
        "/api/reactions",
        json={"target_type": "law", "target_id": "901766", "reaction": 1},
        headers={"X-Dev-User": "tester"},
    )
    assert resp.status_code == 403


async def test_reaction_rejects_odd_target_id(client):
    resp = await client.post(
        "/api/reactions",
        json={"target_type": "law", "target_id": "x" * 51, "reaction": 1},
        headers={"X-Dev-User": "tester"},
    )
    assert resp.status_code == 422


async def test_healthz(client):
    assert (await client.get("/healthz")).json() == {"status": "ok"}
