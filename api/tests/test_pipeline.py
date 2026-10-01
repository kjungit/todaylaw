"""픽스처 → 수집 → 비교표 → 요약까지 파이프라인 전 구간."""

from __future__ import annotations

from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy import func, select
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
    LawVersion,
    SyncRun,
)
from app.models.enums import ChangeType, ItemType

RANGES = ["20240301~20240331", "20260901~20260930"]


@pytest_asyncio.fixture
async def ingested(session, fixtures_dir, archive):
    law_client = FixtureLawClient(fixtures_dir)
    assembly_client = FixtureAssemblyClient(fixtures_dir)
    await law_sync(session, law_client, archive, RANGES)
    await bill_sync(session, assembly_client)
    await ai_summary(
        session, StubSummarizer(), archive, prompt_version=STUB_VERSION, model="stub"
    )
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
    assert total == 8  # 2026-09 의 7건 + 2024-03 의 1건(자동차관리법 구버전)


async def test_diff_table_is_built(ingested):
    """개정 전/후 비교표 — 이 서비스의 시그니처."""
    diffs = await _diffs_of(ingested, "001766", date(2026, 9, 21))
    by_label = {d.article_no: d for d in diffs}

    changed = by_label["제43조제2항"]
    assert changed.change_type is ChangeType.amend
    assert changed.parse_confidence == 1.0
    assert "2년마다" in changed.before_text
    assert "3년마다" in changed.after_text
    assert changed.raw_clause

    inserted = by_label["제43조의2"]
    assert inserted.change_type is ChangeType.insert
    assert inserted.before_text is None, "신설 조문은 개정 전이 존재하지 않는다"
    assert "검사 유예" in inserted.after_text


async def test_full_articles_are_not_stored_in_db():
    """전체 조문 테이블은 없다. 조문 원문은 아카이브에만 있다."""
    assert "law_articles" not in Base.metadata.tables
    assert "law_article_diffs" in Base.metadata.tables


async def test_bodies_are_archived(ingested, archive):
    assert await archive.get("263184") is not None  # 자동차관리법 개정 후
    assert await archive.get("251003") is not None  # 자동차관리법 개정 전


async def test_previous_body_is_fetched_when_not_archived(session, fixtures_dir, archive):
    """직전 버전이 이번 수집 범위 밖이면 아카이브에 없다 → 본문 API 를 한 번 더 호출한다."""
    client = FixtureLawClient(fixtures_dir)
    await law_sync(session, client, archive, ["20240301~20240331"])  # 구버전 행만 확보

    (archive.base_dir / "law" / "251003.json").unlink()  # 구버전 원문 유실 상황
    calls: list[str] = []
    original = client.detail

    async def counting_detail(mst: str):
        calls.append(mst)
        return await original(mst)

    client.detail = counting_detail  # type: ignore[method-assign]
    await law_sync(session, client, archive, ["20260901~20260930"])

    assert "251003" in calls, "직전 버전 본문을 재조회해야 한다"
    assert await archive.get("251003") is not None, "재조회한 본문은 아카이브된다"
    diffs = await _diffs_of(session, "001766", date(2026, 9, 21))
    assert any(d.parse_confidence == 1.0 for d in diffs)


async def test_missing_previous_version_is_low_confidence_not_failure(ingested):
    """초기 백필 시점에는 이전 버전이 없다. 그래도 파이프라인은 멈추지 않는다."""
    diffs = await _diffs_of(ingested, "001234")  # 주택임대차보호법 — 버전 1개뿐
    assert diffs
    assert all(0 < d.parse_confidence < 0.5 for d in diffs)
    assert all(d.raw_clause for d in diffs)


async def test_unparseable_amendment_is_isolated(ingested):
    """최저임금법 개정문은 지원하지 않는 표현 → confidence 0 으로 격리되고 원문은 보존된다."""
    diffs = await _diffs_of(ingested, "001900")
    assert diffs
    assert all(d.parse_confidence == 0 for d in diffs)
    assert all(d.raw_clause for d in diffs), "원문 개정문은 보존되어야 한다"


async def test_law_without_amendment_has_no_diff(ingested):
    """개정문 노드가 없는 법령(소상공인법)은 비교표가 없다 — 정상."""
    assert await _diffs_of(ingested, "002100") == []


@pytest.mark.parametrize(
    ("change_type", "before", "after", "confidence", "ok"),
    [
        (ChangeType.amend, None, "후", 1.0, False),  # 개정인데 전이 없음
        (ChangeType.insert, "전", "후", 1.0, False),  # 신설인데 전이 있음
        (ChangeType.delete, "전", "후", 1.0, False),  # 삭제인데 후가 있음
        (ChangeType.amend, "전", "후", 1.0, True),
        (ChangeType.amend, None, None, 0.0, True),  # 저신뢰 행은 원문만 있어도 된다
    ],
)
async def test_diff_text_check_constraint(session, change_type, before, after, confidence, ok):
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
            parse_confidence=confidence,
            raw_clause="제1조를 …",
        )
    )
    if ok:
        await session.flush()
    else:
        with pytest.raises(IntegrityError):
            await session.flush()


async def test_bills_and_proposers(ingested):
    assert await ingested.scalar(select(func.count()).select_from(Bill)) == 5
    assert await ingested.scalar(select(func.count()).select_from(BillProposer)) == 9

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


@pytest.mark.parametrize("law_id", ["001766", "001234", "001900"])
async def test_reingest_is_idempotent(session, fixtures_dir, archive, law_id):
    """배치를 두 번 돌려도 버전·비교표가 중복되지 않는다."""
    client = FixtureLawClient(fixtures_dir)
    await law_sync(session, client, archive, RANGES)
    first = await session.scalar(select(func.count()).select_from(LawVersion))
    first_diffs = len(await _diffs_of(session, law_id))
    await law_sync(session, client, archive, RANGES)
    second = await session.scalar(select(func.count()).select_from(LawVersion))
    assert first == second
    assert len(await _diffs_of(session, law_id)) == first_diffs
