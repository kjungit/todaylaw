"""수집 배치 잡.

배치가 조용히 죽는 것이 최대 운영 리스크다(`.docs/02_기술스택.md` 8절).
그래서 모든 잡은 `sync_runs` 에 시작/종료/건수/에러를 남기고,
개별 항목 실패는 잡 전체를 죽이지 않고 `ingest_failures` 로 격리한다.
"""

from __future__ import annotations

import calendar
import json
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.summarizer import DiffPair, Summarizer, SummaryContext
from app.ingest import repository as repo
from app.ingest.client import AssemblyClient, LawClient
from app.models import AISummary, ArticleDiff, Bill, Law, LawArticle, LawVersion, SyncRun
from app.models.enums import DiffParseStatus, ItemType
from app.parsers.assembly import AssemblyApiError, parse_bill_list, parse_proposers
from app.parsers.law_article import parse_law_body
from app.parsers.law_list import parse_law_search

log = logging.getLogger(__name__)


@dataclass(slots=True)
class JobResult:
    fetched: int = 0
    upserted: int = 0
    failed: int = 0
    notes: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.notes is None:
            self.notes = []


class run_tracked:  # noqa: N801 — 컨텍스트 매니저로 쓰는 이름
    """sync_runs 기록을 보장하는 컨텍스트 매니저."""

    def __init__(self, session: AsyncSession, job_name: str) -> None:
        self.session = session
        self.job_name = job_name
        self.run: SyncRun | None = None
        self.result = JobResult()

    async def __aenter__(self) -> run_tracked:
        self.run = SyncRun(job_name=self.job_name, status="running")
        self.session.add(self.run)
        await self.session.flush()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        assert self.run is not None
        self.run.finished_at = datetime.now(UTC)
        self.run.items_fetched = self.result.fetched
        self.run.items_upserted = self.result.upserted
        self.run.items_failed = self.result.failed
        if exc is not None:
            self.run.status = "failed"
            self.run.error_message = f"{type(exc).__name__}: {exc}"[:2000]
        elif self.result.failed:
            self.run.status = "partial"
        else:
            self.run.status = "success"
        if self.result.notes:
            self.run.cursor_state = {"notes": self.result.notes}
        await self.session.commit()
        return False  # 예외를 삼키지 않는다


# --- 법령 ------------------------------------------------------------------

def month_range(year: int, month: int) -> str:
    """`(2026, 9)` → `"20260901~20260930"`. 법제처 efYd 범위 조회 형식."""
    first = date(year, month, 1)
    last_day = calendar.monthrange(year, month)[1]
    return f"{first:%Y%m%d}~{date(year, month, last_day):%Y%m%d}"


def default_law_ranges(today: date | None = None) -> list[str]:
    """기본 수집 범위: 이번 달 + 다음 달 시행 법령.

    `efYd` 범위 조회가 지원되므로 한 달치가 **호출 1회**다.
    """
    today = today or date.today()
    if today.month == 12:
        next_year, next_month = today.year + 1, 1
    else:
        next_year, next_month = today.year, today.month + 1
    return [month_range(today.year, today.month), month_range(next_year, next_month)]


async def law_sync(
    session: AsyncSession,
    client: LawClient,
    ranges: list[str],
    *,
    max_pages: int = 20,
) -> JobResult:
    async with run_tracked(session, "law_sync") as tracker:
        result = tracker.result
        touched: list[int] = []
        law_ids: set[str] = set()

        # 1단계: 목록 + 본문 적재. 비교표는 아직 만들지 않는다.
        for ef_yd in ranges:
            for page in range(1, max_pages + 1):
                payload = await client.search(ef_yd, page=page)
                rows = parse_law_search(payload)
                if not rows:
                    break
                result.fetched += len(rows)
                for row in rows:
                    try:
                        await repo.upsert_law(session, row)
                        version = await repo.upsert_law_version(session, row)
                        law_ids.add(row.law_id)
                        await _ingest_body(session, client, row, version, result)
                        touched.append(version.id)
                        result.upserted += 1
                    except Exception as exc:  # noqa: BLE001 — 한 건 실패로 배치를 죽이지 않는다
                        result.failed += 1
                        log.warning("법령 적재 실패 %s: %s", row.law_id, exc)
                        await repo.record_failure(
                            session,
                            source="law_api",
                            source_id=row.law_id,
                            raw_payload=json.dumps(row.raw, ensure_ascii=False),
                            error=exc,
                        )
                if len(rows) < 100:
                    break

        # 2단계: expiry 체인 역채움. 적재 순서와 무관하게 멱등이다.
        for law_id in law_ids:
            await repo.backfill_expiry_dates(session, law_id)

        # 3단계: 비교표. 이전 버전 조문이 모두 들어온 뒤에 만들어야 한다.
        diff_stats = await _build_all_diffs(session, touched)
        result.notes.append(f"diffs={diff_stats}")
        await session.commit()
        return result


async def _ingest_body(
    session: AsyncSession,
    client: LawClient,
    row,
    version: LawVersion,
    result: JobResult,
) -> None:
    """본문(조문) 수집. 법령 1건당 1회 호출이라 백필 시 가장 비싼 구간이다."""
    if not row.serial_no:
        result.notes.append(f"{row.law_id}: 법령일련번호 없음 → 본문 생략")
        return
    try:
        payload = await client.detail(row.serial_no)
    except FileNotFoundError:
        # 픽스처 모드에서 본문 파일이 없는 경우 — 목록만으로도 서비스는 동작한다.
        result.notes.append(f"{row.serial_no}: 본문 픽스처 없음")
        return

    body = parse_law_body(payload)
    await repo.replace_articles(session, version.id, body.articles)
    version.raw_payload = {**(version.raw_payload or {}), "개정문": body.amendment_lines}


async def _build_all_diffs(session: AsyncSession, version_ids: list[int]) -> dict[str, int]:
    """비교표를 시행일 순으로 생성한다."""
    if not version_ids:
        return {}
    rows = await session.execute(
        select(LawVersion)
        .where(LawVersion.id.in_(version_ids))
        .order_by(LawVersion.law_id, LawVersion.effective_date)
    )
    stats: dict[str, int] = {}
    for version in rows.scalars():
        lines = (version.raw_payload or {}).get("개정문") or []
        diffs = await repo.build_article_diffs(session, version, list(lines))
        for diff in diffs:
            key = diff.parse_status.value
            stats[key] = stats.get(key, 0) + 1
    return stats


# --- 의안 ------------------------------------------------------------------

async def bill_sync(
    session: AsyncSession,
    client: AssemblyClient,
    propose_dt: str | None = None,
) -> JobResult:
    async with run_tracked(session, "bill_sync") as tracker:
        result = tracker.result
        try:
            payload = await client.bills(propose_dt=propose_dt)
            bills = parse_bill_list(payload)
        except AssemblyApiError as exc:
            if not exc.is_no_data:
                raise
            # '해당 데이터 없음'은 장애가 아니다.
            result.notes.append(str(exc))
            await session.commit()
            return result

        result.fetched = len(bills)
        for parsed in bills:
            try:
                await repo.upsert_bill(session, parsed)
                result.upserted += 1
            except Exception as exc:  # noqa: BLE001
                result.failed += 1
                log.warning("의안 적재 실패 %s: %s", parsed.bill_id, exc)
                await repo.record_failure(
                    session,
                    source="assembly_api",
                    source_id=parsed.bill_id,
                    raw_payload=json.dumps(parsed.raw, ensure_ascii=False),
                    error=exc,
                )

        try:
            proposers = parse_proposers(await client.proposers())
            count = await repo.upsert_proposers(session, proposers)
            result.notes.append(f"proposers={count}")
        except AssemblyApiError as exc:
            if not exc.is_no_data:
                raise
            result.notes.append(f"proposers: {exc}")

        await session.commit()
        return result


# --- AI 요약 ---------------------------------------------------------------

async def ai_summary(
    session: AsyncSession,
    summarizer: Summarizer,
    *,
    prompt_version: str,
    model: str,
    limit: int = 500,
) -> JobResult:
    """신규 항목만 요약하고 캐싱한다. 사용자 요청 시에는 절대 호출되지 않는다."""
    async with run_tracked(session, "ai_summary") as tracker:
        result = tracker.result
        existing = {
            (row.target_type, row.target_id)
            for row in (
                await session.execute(
                    select(AISummary.target_type, AISummary.target_id).where(
                        AISummary.prompt_version == prompt_version
                    )
                )
            )
        }

        for ctx in await _law_contexts(session, limit):
            if (ItemType.law, ctx.target_id) in existing:
                continue
            result.fetched += 1
            if await _store(session, summarizer, ctx, model, prompt_version):
                result.upserted += 1
            else:
                result.notes.append(f"law:{ctx.target_id} 재료 없음 → 요약 생략")

        for ctx in await _bill_contexts(session, limit):
            if (ItemType.bill, ctx.target_id) in existing:
                continue
            result.fetched += 1
            if await _store(session, summarizer, ctx, model, prompt_version):
                result.upserted += 1
            else:
                result.notes.append(f"bill:{ctx.target_id} 제안이유 없음 → 요약 생략")

        await session.commit()
        return result


async def _store(
    session: AsyncSession,
    summarizer: Summarizer,
    ctx: SummaryContext,
    model: str,
    prompt_version: str,
) -> bool:
    summary = summarizer.summarize(ctx)
    if summary is None:
        return False
    session.add(
        AISummary(
            target_type=ctx.target_type,
            target_id=ctx.target_id,
            easy_name=summary.easy_name,
            one_liner=summary.one_liner,
            summary=summary.summary,
            model=summary.model or model,
            prompt_version=summary.prompt_version or prompt_version,
        )
    )
    await session.flush()
    return True


async def _law_contexts(session: AsyncSession, limit: int) -> list[SummaryContext]:
    rows = await session.execute(
        select(LawVersion, Law)
        .join(Law, Law.law_id == LawVersion.law_id)
        .where(LawVersion.is_current.is_(True))
        .order_by(LawVersion.effective_date.desc())
        .limit(limit)
    )
    contexts: list[SummaryContext] = []
    for version, law in rows:
        diffs = await _diff_pairs(session, version.id)
        first_article = await session.execute(
            select(LawArticle.content)
            .where(LawArticle.law_version_id == version.id)
            .order_by(LawArticle.ordering)
            .limit(1)
        )
        contexts.append(
            SummaryContext(
                target_type=ItemType.law,
                target_id=law.law_id,
                official_name=law.name,
                short_name=law.short_name,
                revision_type=version.revision_type.value if version.revision_type else None,
                dept_name=law.dept_name,
                effective_date=version.effective_date,
                source_text=first_article.scalar_one_or_none(),
                diffs=diffs,
            )
        )
    return contexts


async def _diff_pairs(session: AsyncSession, version_id: int) -> list[DiffPair]:
    rows = await session.execute(
        select(ArticleDiff)
        .where(
            ArticleDiff.law_version_id == version_id,
            ArticleDiff.parse_status != DiffParseStatus.failed,
        )
        .order_by(ArticleDiff.ordering)
    )
    return [
        DiffPair(
            article_label=format_article_label(d.article_no, d.article_sub_no, d.paragraph_no),
            before=d.before_text,
            after=d.after_text,
        )
        for d in rows.scalars()
    ]


def format_article_label(article_no: str, sub_no: str, paragraph_no: str) -> str:
    label = f"제{article_no}조"
    if sub_no:
        label += f"의{sub_no}"
    if paragraph_no:
        label += f"제{paragraph_no}항"
    return label


async def _bill_contexts(session: AsyncSession, limit: int) -> list[SummaryContext]:
    rows = await session.execute(
        select(Bill).order_by(Bill.propose_date.desc()).limit(limit)
    )
    return [
        SummaryContext(
            target_type=ItemType.bill,
            target_id=bill.bill_id,
            official_name=bill.name,
            committee=bill.committee,
            propose_date=bill.propose_date,
            # 제안이유가 비면 has_material 이 False 가 되어 요약이 생략된다.
            source_text=bill.proposal_reason,
        )
        for bill in rows.scalars()
    ]
