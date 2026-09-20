"""픽스처 → 수집 → 비교표 → 요약까지 파이프라인 전 구간."""

from __future__ import annotations

from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.ai.stub import PROMPT_VERSION as STUB_VERSION
from app.ai.stub import StubSummarizer
from app.ingest.fixture import FixtureAssemblyClient, FixtureLawClient
from app.ingest.jobs import ai_summary, bill_sync, law_sync
from app.models import AISummary, ArticleDiff, Bill, BillProposer, LawVersion, SyncRun
from app.models.enums import DiffParseStatus, ItemType

RANGES = ["20240301~20240331", "20260901~20260930"]


@pytest_asyncio.fixture
async def ingested(session, fixtures_dir):
    law_client = FixtureLawClient(fixtures_dir)
    assembly_client = FixtureAssemblyClient(fixtures_dir)
    await law_sync(session, law_client, RANGES)
    await bill_sync(session, assembly_client)
    await ai_summary(
        session, StubSummarizer(), prompt_version=STUB_VERSION, model="stub"
    )
    return session


async def test_law_ingest_counts(ingested):
    total = await ingested.scalar(select(func.count()).select_from(LawVersion))
    assert total == 8  # 2026-09 의 7건 + 2024-03 의 1건(자동차관리법 구버전)


async def test_diff_table_is_built(ingested):
    """개정 전/후 비교표 — 이 서비스의 시그니처."""
    rows = await ingested.execute(
        select(ArticleDiff, LawVersion)
        .join(LawVersion, LawVersion.id == ArticleDiff.law_version_id)
        .where(LawVersion.law_id == "001766", LawVersion.effective_date == date(2026, 9, 21))
        .order_by(ArticleDiff.ordering)
    )
    diffs = [d for d, _ in rows]
    by_article = {(d.article_no, d.article_sub_no, d.paragraph_no): d for d in diffs}

    changed = by_article[("43", "", "2")]
    assert changed.parse_status is DiffParseStatus.ok
    assert "2년마다" in changed.before_text
    assert "3년마다" in changed.after_text

    inserted = by_article[("43", "2", "")]
    assert inserted.before_text is None, "신설 조문은 개정 전이 존재하지 않는다"
    assert "검사 유예" in inserted.after_text


async def test_missing_previous_version_is_partial_not_failure(ingested):
    """초기 백필 시점에는 이전 버전이 없다. 그래도 파이프라인은 멈추지 않는다."""
    rows = await ingested.execute(
        select(ArticleDiff, LawVersion)
        .join(LawVersion, LawVersion.id == ArticleDiff.law_version_id)
        .where(LawVersion.law_id == "001234")  # 주택임대차보호법 — 버전 1개뿐
    )
    diffs = [d for d, _ in rows]
    assert diffs
    assert all(d.parse_status is DiffParseStatus.partial for d in diffs)


async def test_unparseable_amendment_is_isolated(ingested):
    """최저임금법 개정문은 지원하지 않는 표현 → failed 로 격리되고 원문은 보존된다."""
    rows = await ingested.execute(
        select(ArticleDiff, LawVersion)
        .join(LawVersion, LawVersion.id == ArticleDiff.law_version_id)
        .where(LawVersion.law_id == "001900")
    )
    diffs = [d for d, _ in rows]
    assert diffs
    assert all(d.parse_status is DiffParseStatus.failed for d in diffs)
    assert all(d.amendment_clause for d in diffs), "원문 개정문은 보존되어야 한다"


async def test_law_without_amendment_has_no_diff(ingested):
    """개정문 노드가 없는 법령(소상공인법)은 비교표가 없다 — 정상."""
    rows = await ingested.execute(
        select(func.count())
        .select_from(ArticleDiff)
        .join(LawVersion, LawVersion.id == ArticleDiff.law_version_id)
        .where(LawVersion.law_id == "002100")
    )
    assert rows.scalar_one() == 0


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
async def test_reingest_is_idempotent(session, fixtures_dir, law_id):
    """배치를 두 번 돌려도 버전이 중복되지 않는다."""
    client = FixtureLawClient(fixtures_dir)
    await law_sync(session, client, RANGES)
    first = await session.scalar(select(func.count()).select_from(LawVersion))
    await law_sync(session, client, RANGES)
    second = await session.scalar(select(func.count()).select_from(LawVersion))
    assert first == second
