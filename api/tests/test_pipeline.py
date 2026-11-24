"""픽스처 → 수집 → 비교표 → 요약까지 파이프라인 전 구간."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.ai.stub import PROMPT_VERSION as STUB_VERSION
from app.ai.stub import StubSummarizer
from app.ingest.fixture import FixtureAssemblyClient, FixtureLawClient
from app.ingest.jobs import ai_summary, bill_sync, law_sync
from app.models import (
    AISummary,
    ArticleDiff,
    Base,
    Bill,
    BillProposer,
    Law,
    LawHierarchy,
    LawVersion,
    SyncRun,
)
from app.models.enums import ChangeType, DiffSource, ItemType, LawRelation

RANGES = ["20240301~20240331", "20260901~20260930"]


@pytest_asyncio.fixture
async def ingested(session, fixtures_dir):
    law_client = FixtureLawClient(fixtures_dir)
    assembly_client = FixtureAssemblyClient(fixtures_dir)
    await law_sync(session, law_client, RANGES)
    await bill_sync(session, assembly_client)
    await ai_summary(session, StubSummarizer(), prompt_version=STUB_VERSION, model="stub")
    return session


async def _diffs_of(session, law_id: str, effective: date | None = None) -> list[ArticleDiff]:
    stmt = (
        select(ArticleDiff)
        .join(LawVersion, LawVersion.id == ArticleDiff.law_version_id)
        .where(LawVersion.law_id == law_id)
        .order_by(ArticleDiff.ordering)
    )
    if effective is not None:
        stmt = stmt.where(LawVersion.effective_date == effective)
    return list((await session.execute(stmt)).scalars())


async def test_law_ingest_counts(ingested):
    total = await ingested.scalar(select(func.count()).select_from(LawVersion))
    assert total == 11  # 2026-09 목록 10건(하위법령 3 포함) + 2024-03 의 1건(자동차관리법 구버전)


async def test_diff_table_from_old_and_new_api(ingested):
    """개정 전/후 비교표 — 법제처 신구법 API 가 준 구조문/신조문을 그대로 옮긴다."""
    diffs = await _diffs_of(ingested, "901766", date(2026, 9, 21))
    by_label = {d.article_no: d for d in diffs}
    # ① 은 (생 략) ↔ (현행과 같음) 이라 바뀐 행이 아니다 → 제외
    assert set(by_label) == {"제43조제2항", "제43조의2", "제44조"}
    assert all(d.source is DiffSource.api for d in diffs)
    assert all(d.old_and_new_seq == "900184" for d in diffs)

    changed = by_label["제43조제2항"]
    assert changed.change_type is ChangeType.amend
    assert changed.article_title == "자동차검사"
    assert "2년마다" in changed.before_text
    assert "3년마다" in changed.after_text
    assert "<span" not in changed.after_text, "강조 태그는 벗겨야 한다"

    inserted = by_label["제43조의2"]
    assert inserted.change_type is ChangeType.insert
    assert inserted.before_text is None, "<신 설> 표식은 개정 전 없음으로 바뀐다"
    assert "검사 유예" in inserted.after_text


async def test_full_articles_are_not_stored():
    """전체 조문 테이블은 없다. 비교표에 쓰는 바뀐 조문만 저장한다."""
    assert "law_articles" not in Base.metadata.tables
    assert "law_article_diffs" in Base.metadata.tables
    assert "raw_payload" not in LawVersion.__table__.columns
    assert "raw_payload" not in Bill.__table__.columns


async def test_previous_version_body_is_never_fetched(session, fixtures_dir):
    """개정 전 조문은 신구법 API 가 주므로, 수집 범위 밖의 이전 버전 본문을 조회하지 않는다."""
    client = FixtureLawClient(fixtures_dir)
    await law_sync(session, client, ["20240301~20240331"])  # 구버전 행 확보
    calls: list[str] = []
    original = client.detail

    async def counting_detail(mst: str):
        calls.append(mst)
        return await original(mst)

    client.detail = counting_detail  # type: ignore[method-assign]
    await law_sync(session, client, ["20260901~20260930"])
    assert "951003" not in calls


async def test_missing_old_and_new_falls_back_to_raw(ingested):
    """신구법 '존재여부 N'(주택임대차) · 목록에 없음(최저임금) → 개정문 원문만 남긴다."""
    for law_id in ("901234", "901900"):
        diffs = await _diffs_of(ingested, law_id)
        assert diffs, law_id
        assert all(d.source is DiffSource.raw for d in diffs)
        assert all(d.raw_clause for d in diffs), "원문 개정문은 보존되어야 한다"
        assert all(d.before_text is None and d.after_text is None for d in diffs)


async def test_law_without_amendment_has_no_diff(ingested):
    """신구법도 개정문도 없는 법령(소상공인법)은 비교표가 없다 — 정상."""
    assert await _diffs_of(ingested, "902100") == []


async def test_hierarchy_is_linked_by_exact_name_prefix(ingested):
    rows = (
        await ingested.execute(select(LawHierarchy).order_by(LawHierarchy.child_law_id))
    ).scalars().all()
    assert [(h.parent_law_id, h.child_law_id, h.relation) for h in rows] == [
        ("901766", "904766", LawRelation.enforcement_decree),
        ("901766", "905766", LawRelation.enforcement_rule),
    ], "직제 시행규칙은 모법명('…직제')이 없으므로 연결되지 않는다"


async def test_subordinate_summary_gets_parent_context(ingested):
    """하위법령 요약에는 모법 맥락이 들어간다 (스텁은 one_liner 에 드러난다)."""
    summary = await ingested.scalar(
        select(AISummary).where(
            AISummary.target_type == ItemType.law, AISummary.target_id == "904766"
        )
    )
    assert summary is not None
    assert "자동차관리법 (2026-09-21 시행)" in summary.one_liner


async def test_raw_extra_keeps_only_unmapped_fields(ingested):
    """Supabase 용량 — 전체 응답이 아니라 매핑 안 한 필드만. 인증키 박힌 링크는 절대 보관 안 함."""
    stored_json_null = await ingested.scalar(
        select(func.count()).select_from(LawVersion).where(
            func.jsonb_typeof(LawVersion.raw_extra) == "null"
        )
    )
    assert stored_json_null == 0, "빈 raw_extra 는 JSON null 이 아니라 SQL NULL 이어야 한다"
    rows = (await ingested.execute(select(LawVersion.raw_extra))).scalars().all()
    for extra in rows:
        if extra is None:
            continue
        assert "법령상세링크" not in extra
        assert "법령ID" not in extra and "시행일자" not in extra


@pytest.mark.parametrize(
    ("change_type", "before", "after", "source", "ok"),
    [
        (ChangeType.amend, None, "후", DiffSource.api, False),  # 개정인데 전이 없음
        (ChangeType.insert, "전", "후", DiffSource.api, False),  # 신설인데 전이 있음
        (ChangeType.delete, "전", "후", DiffSource.api, False),  # 삭제인데 후가 있음
        (ChangeType.amend, "전", "후", DiffSource.api, True),
        (ChangeType.amend, None, None, DiffSource.raw, True),  # raw 는 원문만 있어도 된다
    ],
)
async def test_diff_text_check_constraint(session, change_type, before, after, source, ok):
    session.add(Law(law_id="X", name="테스트법"))
    version = LawVersion(law_id="X", effective_date=date(2026, 1, 1))
    session.add(version)
    await session.flush()
    session.add(
        ArticleDiff(
            law_version_id=version.id,
            article_no="제1조",
            change_type=change_type,
            before_text=before,
            after_text=after,
            source=source,
            raw_clause="제1조를 …",
        )
    )
    if ok:
        await session.flush()
    else:
        with pytest.raises(IntegrityError):
            await session.flush()


async def test_bills_and_proposers(ingested):
    assert await ingested.scalar(select(func.count()).select_from(Bill)) == 6
    assert await ingested.scalar(select(func.count()).select_from(BillProposer)) == 9

    # 정부 제출 — 명단 API 대상이 아니다. 목록 표기를 그대로 둔다.
    gov = await ingested.get(Bill, "PRC_G8H2I6J7K9L0")
    assert gov.proposer == "정부" and gov.proposer_kind == "정부"
    assert gov.proposal_reason.startswith("제안이유")  # 정부안은 제안이유/주요내용이 나뉘어 온다

    primary = await ingested.execute(
        select(BillProposer).where(
            BillProposer.bill_id == "PRC_A2B6C0D1E2F3", BillProposer.is_primary.is_(True)
        )
    )
    assert [p.member_name for p in primary.scalars()] == ["홍길동"]


async def test_summary_is_skipped_when_no_material(ingested):
    """제안이유가 없는 법안은 요약을 만들지 않는다 (환각 방지)."""
    rows = await ingested.execute(
        select(AISummary.target_id).where(AISummary.target_type == ItemType.bill)
    )
    summarized = set(rows.scalars())
    assert "PRC_D5E9F3G4H6I7" not in summarized  # 아동복지법 — SUMMARY 가 빈 문자열
    assert "PRC_A2B6C0D1E2F3" in summarized


async def test_summaries_never_hold_facts():
    """가드레일: ai_summaries 에는 사실 필드가 컬럼으로 존재하지 않아야 한다."""
    columns = set(AISummary.__table__.columns.keys())
    forbidden = {"effective_date", "promulgation_date", "propose_date", "status", "dept_name"}
    assert columns & forbidden == set()


async def test_sync_runs_are_recorded(ingested):
    """배치가 조용히 죽는 것을 감지하려면 실행 기록이 남아야 한다."""
    rows = await ingested.execute(select(SyncRun))
    runs = {r.job_name: r for r in rows.scalars()}
    assert set(runs) == {"law_sync", "bill_sync", "ai_summary"}
    for run in runs.values():
        assert run.status == "success"
        assert run.finished_at is not None


@pytest.mark.parametrize("law_id", ["901766", "901234", "901900"])
async def test_reingest_is_idempotent(session, fixtures_dir, law_id):
    """배치를 두 번 돌려도 버전·비교표·위계가 중복되지 않는다."""
    client = FixtureLawClient(fixtures_dir)
    await law_sync(session, client, RANGES)
    first = await session.scalar(select(func.count()).select_from(LawVersion))
    first_diffs = len(await _diffs_of(session, law_id))
    await law_sync(session, client, RANGES)
    assert await session.scalar(select(func.count()).select_from(LawHierarchy)) == 2
    second = await session.scalar(select(func.count()).select_from(LawVersion))
    assert first == second
    assert len(await _diffs_of(session, law_id)) == first_diffs


async def test_db_error_on_one_law_does_not_abort_batch(session, fixtures_dir, monkeypatch):
    """한 건이 DB 오류(예: 컬럼 길이 초과)를 내도 나머지는 적재되고, 실패는 격리 기록된다."""
    from sqlalchemy import text

    from app.ingest import repository as repo
    from app.models import IngestFailure

    original = repo.upsert_law

    async def flaky(sess, row):
        if row.law_id == "901766":
            await sess.execute(text("SELECT 1/0"))  # 트랜잭션을 abort 시키는 실제 DB 오류
        return await original(sess, row)

    monkeypatch.setattr(repo, "upsert_law", flaky)
    result = await law_sync(session, FixtureLawClient(fixtures_dir), RANGES)

    assert result.failed >= 1
    assert await session.scalar(select(func.count()).select_from(LawVersion)) > 0
    failures = (await session.execute(select(IngestFailure.source_id))).scalars().all()
    assert "901766" in failures


async def test_joint_ministry_dept_code_fits(session):
    """공동 소관 법령은 소관부처코드가 쉼표로 이어져 온다."""
    session.add(
        Law(
            law_id="010126",
            name="방위사업법 시행령",
            dept_code="1290000,1451000,1690000",
            dept_name="국방부,외교부,산업통상부",
        )
    )
    await session.flush()


class _CountingAssembly(FixtureAssemblyClient):
    """호출 횟수를 센다. 2페이지 이상을 흉내 내려면 page_rows 를 준다."""

    def __init__(self, fixtures_dir, page_rows=None):
        super().__init__(fixtures_dir)
        self.calls: dict[str, int] = {}
        self.page_rows = page_rows

    def _hit(self, name):
        self.calls[name] = self.calls.get(name, 0) + 1

    async def bills(self, p_index=1, p_size=100):
        self._hit("bills")
        payload = await super().bills(1, p_size)
        if self.page_rows is None:
            return payload if p_index == 1 else self._empty(payload)
        key = next(iter(payload))
        rows = payload[key][1]["row"]
        chunk = rows[(p_index - 1) * self.page_rows : p_index * self.page_rows]
        return {key: [payload[key][0], {"row": chunk}]}

    async def summary(self, bill_no):
        self._hit("summary")
        return await super().summary(bill_no)

    async def proposers(self, bill_id):
        self._hit("proposers")
        return await super().proposers(bill_id)


async def test_bill_sync_stops_paging_at_since(session, fixtures_dir):
    """발의일 필터가 없으므로 내림차순 목록을 넘기다 기준일보다 오래된 페이지에서 멈춘다."""
    client = _CountingAssembly(fixtures_dir, page_rows=2)
    result = await bill_sync(session, client, date(2026, 9, 21), page_size=2)
    assert result.fetched == 4  # 9/21 발의 4건
    assert client.calls["bills"] == 3  # 3페이지째에서 2025년 건을 보고 멈춘다 (6건 전부 보지 않음)


async def test_bill_sync_fetches_extras_once(session, fixtures_dir):
    """제안이유·명단은 아직 없는 의안만 부른다 — 매일 배치가 같은 의안을 다시 부르지 않게."""
    client = _CountingAssembly(fixtures_dir)
    await bill_sync(session, client)
    first = dict(client.calls)
    assert first["proposers"] == 5  # 의원 발의 5건만 (정부 제출 1건 제외)
    await bill_sync(session, client)
    assert client.calls["proposers"] == first["proposers"]
    # 제안이유가 빈 의안(아동복지법)만 다시 확인한다
    assert client.calls["summary"] == first["summary"] + 1


async def test_live_sample_bills_fit_schema(session, fixtures_dir):
    """실응답 BILL_ID 는 34자다 — 추정 픽스처(16자)로는 컬럼 길이 문제가 드러나지 않았다."""
    import json

    from app.ingest import repository as repo
    from app.parsers.assembly import parse_bill_list, parse_proposers

    sample = json.loads((fixtures_dir / "assembly_live_sample.json").read_text(encoding="utf-8"))
    for bill in parse_bill_list(sample["bills"]):
        await repo.upsert_bill(session, bill)
    await repo.upsert_proposers(session, parse_proposers(sample["proposers"]))
    assert await session.scalar(select(func.count()).select_from(Bill)) == 3
    assert await session.scalar(select(func.count()).select_from(BillProposer)) == 11


async def test_live_data_guard(session, fixtures_dir):
    """픽스처 ID 는 9xxxxx 대역 — 실제 법령ID 와 겹치면 로컬 DB 에서 실데이터를 덮어쓴다."""
    from app.ingest.jobs import live_data_present

    await law_sync(session, FixtureLawClient(fixtures_dir), RANGES)
    assert not await live_data_present(session)
    ids = (await session.execute(select(Law.law_id))).scalars().all()
    assert ids and all(i.startswith("9") for i in ids)

    session.add(Law(law_id="001766", name="산업안전보건법"))  # 실제 001766
    await session.flush()
    assert await live_data_present(session)


async def test_bill_refresh_updates_status_only(session, fixtures_dir):
    """지난 의안이 가결되면 주간 갱신이 상태만 반영하고, 제안이유·명단은 다시 부르지 않는다."""
    from app.ingest.jobs import bill_refresh
    from app.models import BillStatusLog
    from app.models.enums import BillStatus

    await bill_sync(session, _CountingAssembly(fixtures_dir))
    logs_before = await session.scalar(select(func.count()).select_from(BillStatusLog))

    class _Passed(_CountingAssembly):
        async def bills(self, p_index=1, p_size=100):
            payload = await super().bills(p_index, p_size)
            for block in next(iter(payload.values())):
                for row in block.get("row", []):
                    if row["BILL_ID"] == "PRC_A2B6C0D1E2F3":
                        row.update(PROC_RESULT_CD="수정가결", PROC_DT="2026-10-01")
            return payload

    client = _Passed(fixtures_dir)
    result = await bill_refresh(session, client)
    assert result.upserted == 6
    assert set(client.calls) == {"bills"}  # 목록만
    bill = await session.get(Bill, "PRC_A2B6C0D1E2F3")
    await session.refresh(bill)
    assert bill.status == BillStatus.passed
    logs_after = await session.scalar(select(func.count()).select_from(BillStatusLog))
    assert logs_after == logs_before + 1


class _CountingSummarizer(StubSummarizer):
    """호출 순서를 기록한다. quota 를 주면 그만큼 부른 뒤 '일일 한도 소진' 상태가 된다."""

    def __init__(self, quota=None):
        super().__init__()
        self.seen: list[str] = []
        self.quota = quota
        self.exhausted = False

    def summarize(self, ctx):
        self.seen.append(ctx.target_id)
        if self.quota is not None and len(self.seen) >= self.quota:
            self.exhausted = True
        return super().summarize(ctx)


async def test_ai_summary_budget_and_order(session, fixtures_dir):
    await law_sync(session, FixtureLawClient(fixtures_dir), RANGES)
    await bill_sync(session, FixtureAssemblyClient(fixtures_dir))
    summarizer = _CountingSummarizer()
    result = await ai_summary(
        session,
        summarizer,
        prompt_version=STUB_VERSION,
        model="stub",
        law_budget=2,
        bill_budget=1,
        today=date(2026, 9, 21),
    )
    laws, bills = summarizer.seen[:2], summarizer.seen[2:]
    assert laws[0] == "901766"  # 9/21 시행 법률 중 바뀐 곳이 가장 많은 자동차관리법이 먼저
    assert len(bills) == 1 and bills[0].startswith("PRC_")
    assert result.upserted == 3


async def test_ai_summary_stops_when_quota_exhausted(session, fixtures_dir):
    await law_sync(session, FixtureLawClient(fixtures_dir), RANGES)
    await bill_sync(session, FixtureAssemblyClient(fixtures_dir))
    summarizer = _CountingSummarizer(quota=2)
    result = await ai_summary(session, summarizer, prompt_version=STUB_VERSION, model="stub")
    assert len(summarizer.seen) == 2  # 법령 2건 뒤 한도 소진 → 법안도 부르지 않는다
    assert any("한도 소진" in n for n in result.notes)


async def test_new_prompt_version_replaces_old_summary(ingested):
    """프롬프트 버전을 올려 다시 요약하면 이전 버전은 지워진다 — 목록 중복 방지."""
    await ai_summary(ingested, StubSummarizer(), prompt_version="v-next", model="stub")
    versions = (
        await ingested.execute(
            select(AISummary.prompt_version, func.count())
            .where(AISummary.target_type == ItemType.law, AISummary.target_id == "901766")
            .group_by(AISummary.prompt_version)
        )
    ).all()
    assert len(versions) == 1 and versions[0][1] == 1


async def test_resummarize_since_keeps_older_items_on_old_version(ingested):
    """기준일 이전 시행분은 옛 버전 요약을 그대로 두고, 요약이 아예 없던 것만 새로 만든다."""
    floor = date(2026, 9, 1)
    old_laws = set(
        (
            await ingested.scalars(
                select(LawVersion.law_id).where(LawVersion.effective_date < floor)
            )
        ).all()
    )
    assert old_laws  # 픽스처에 2024-03 시행분이 있어야 의미 있는 테스트
    orphan = sorted(old_laws)[0]
    await ingested.execute(
        delete(AISummary).where(
            AISummary.target_type == ItemType.law, AISummary.target_id == orphan
        )
    )

    class _NextStub(StubSummarizer):
        def summarize(self, ctx):  # 스텁은 자기 버전표를 돌려주므로 새 버전으로 바꿔 단다
            result = super().summarize(ctx)
            return replace(result, prompt_version="v-next") if result else None

    await ai_summary(
        ingested, _NextStub(), prompt_version="v-next", model="stub", resummarize_since=floor
    )
    rows = (
        await ingested.execute(
            select(AISummary.target_id, AISummary.prompt_version).where(
                AISummary.target_type == ItemType.law
            )
        )
    ).all()
    by_law = dict(rows)
    assert by_law[orphan] == "v-next"  # 요약이 없던 것은 기준일 전이라도 만든다
    assert all(by_law[law] == STUB_VERSION for law in old_laws - {orphan})
    assert all(v == "v-next" for law, v in by_law.items() if law not in old_laws)


def test_store_keeps_impact_tag(ingested):
    """SummaryResult.impact 가 그대로 저장되고 목록 밖 값은 parse 단계에서 걸러진다."""
    from app.ai.claude import parse_response, to_result

    data = parse_response('{"easy_name":"a","one_liner":"b","summary":"c","impact":" Life "}')
    assert data is not None and data["impact"] == "life"
    assert to_result(data, "m").impact == "life"
    junk = parse_response('{"easy_name":"a","one_liner":"b","summary":"c","impact":"huge"}')
    assert junk is not None and junk["impact"] is None
    missing = parse_response('{"easy_name":"a","one_liner":"b","summary":"c"}')
    assert missing is not None and missing["impact"] is None


def test_parse_concerns_optional():
    """concerns 는 있으면 다듬어 싣고, 빈 문자열(우려할 점 없음)·누락·엉뚱한 타입은 None."""
    from app.ai.claude import parse_response, to_result

    base = '"easy_name":"a","one_liner":"b","summary":"c"'
    given = parse_response('{' + base + ',"concerns":" 분쟁이 생길 수 있습니다. "}')
    assert given is not None and given["concerns"] == "분쟁이 생길 수 있습니다."
    assert to_result(given, "m").concerns == "분쟁이 생길 수 있습니다."
    assert parse_response('{' + base + ',"concerns":""}')["concerns"] is None  # type: ignore[index]
    assert parse_response('{' + base + '}')["concerns"] is None  # type: ignore[index]
    assert parse_response('{' + base + ',"concerns":["x"]}')["concerns"] is None  # type: ignore[index]


def test_parse_keywords_optional():
    """keywords 는 선택 — '#'·공백을 떼고 3개까지, 목록이 아니면 빈 값. 저장은 쉼표로."""
    from app.ai.claude import parse_response, to_result

    base = '"easy_name":"a","one_liner":"b","summary":"c"'
    words = '["#전세 사기","스마트안경","전세사기","x","y"]'
    data = parse_response('{' + base + ',"keywords":' + words + '}')
    assert data is not None and data["keywords"] == ("전세사기", "스마트안경", "x")
    assert to_result(data, "m").keywords == ("전세사기", "스마트안경", "x")
    assert parse_response('{' + base + '}')["keywords"] == ()  # type: ignore[index]
    assert parse_response('{' + base + ',"keywords":"전세"}')["keywords"] == ()  # type: ignore[index]


class _UpcomingOnlyClient(FixtureLawClient):
    """신구법 목록이 비어 있는 실제 상황 — 시행예정분은 목록에 없다.

    본문은 법령일련번호(MST)로만 열린다. 픽스처 파일은 신구법일련번호로 저장돼 있어
    (법령ID, 공포번호) 로 일련번호 → 파일을 다시 잇는다.
    """

    def __init__(self, base_dir, serial_to_seq):
        super().__init__(base_dir)
        self.serial_to_seq = serial_to_seq
        self.asked: list[str] = []

    async def old_and_new_search(self, ef_yd, page=1, display=100):
        return {"OldAndNewLawSearch": {"totalCnt": "0", "oldAndNew": []}}

    async def old_and_new_detail(self, seq):
        self.asked.append(seq)
        return await super().old_and_new_detail(self.serial_to_seq.get(seq, seq))


async def test_diffs_fetched_by_serial_when_list_is_empty(session, fixtures_dir):
    from app.parsers.law_list import parse_law_search
    from app.parsers.old_and_new import parse_old_and_new_search

    base = FixtureLawClient(fixtures_dir)
    seq_by_key = {
        (e.law_id, e.promulgation_no): e.seq
        for e in parse_old_and_new_search(await base.old_and_new_search("20260901~20260930"))
    }
    serial_to_seq = {
        r.serial_no: seq_by_key[(r.law_id, r.promulgation_no)]
        for r in parse_law_search(await base.search("20260901~20260930"))
        if (r.law_id, r.promulgation_no) in seq_by_key
    }
    client = _UpcomingOnlyClient(fixtures_dir, serial_to_seq)
    await law_sync(session, client, RANGES)

    diffs = await _diffs_of(session, "901766", date(2026, 9, 21))
    assert {d.article_no for d in diffs} == {"제43조제2항", "제43조의2", "제44조"}
    assert all(d.source is DiffSource.api for d in diffs)
    assert "963184" in client.asked  # 자동차관리법 2026-09-21 버전의 법령일련번호


class _ArticleDatesClient(FixtureLawClient):
    """자동차관리법 2026-09-21 공포의 제44조만 나중에 시행되는 경우."""

    async def detail(self, mst):
        payload = await super().detail(mst)
        if mst == "963184":
            payload["법령"]["기본정보"]["조문시행일자문자열"] = "20270101:제44조"
        return payload


async def test_diffs_keep_only_articles_effective_that_day(session, fixtures_dir):
    result = await law_sync(session, _ArticleDatesClient(fixtures_dir), RANGES)

    diffs = await _diffs_of(session, "901766", date(2026, 9, 21))
    assert {d.article_no for d in diffs} == {"제43조제2항", "제43조의2"}
    assert any("'trimmed': 1" in note for note in result.notes)


class _SameDayClient(FixtureLawClient):
    """같은 날 시행되는 자동차관리법 공포가 하나 더 있는 경우 (실데이터 시행일의 4%)."""

    EXTRA = "963185"

    async def search(self, ef_yd, page=1, display=100):
        payload = await super().search(ef_yd, page, display)
        rows = payload["LawSearch"]["law"]
        for row in list(rows):
            if row.get("법령일련번호") == "963184":
                rows.append({**row, "법령일련번호": self.EXTRA, "공포번호": "20999"})
        return payload

    async def detail(self, mst):
        return await super().detail("963184" if mst == self.EXTRA else mst)

    async def old_and_new_detail(self, seq):
        # 두 번째 공포도 같은 비교표 — 조항 라벨이 전부 겹친다 (실데이터 약사법 2026-11-12)
        return await super().old_and_new_detail("900184" if seq == self.EXTRA else seq)


async def test_same_day_promulgations_are_merged(session, fixtures_dir):
    await law_sync(session, _SameDayClient(fixtures_dir), RANGES)

    diffs = await _diffs_of(session, "901766", date(2026, 9, 21))
    seqs = [d.old_and_new_seq for d in diffs]
    assert seqs[0] == "900184" and seqs[-1] == _SameDayClient.EXTRA
    assert [d.ordering for d in diffs] == list(range(len(diffs)))
    labels = [d.article_no for d in diffs]
    assert len(set(labels)) == len(labels) and "제44조 (2)" in labels
