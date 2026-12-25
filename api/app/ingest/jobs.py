"""수집 배치 잡.

배치가 조용히 죽는 것이 최대 운영 리스크다(`.docs/02_기술스택.md` 8절).
그래서 모든 잡은 `sync_runs` 에 시작/종료/건수/에러를 남기고,
개별 항목 실패는 잡 전체를 죽이지 않고 `ingest_failures` 로 격리한다.
"""

from __future__ import annotations

import asyncio
import calendar
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.summarizer import DiffPair, Summarizer, SummaryContext
from app.clock import today_kst
from app.curation import summary_rank
from app.ingest import repository as repo
from app.ingest.client import AssemblyClient, LawClient
from app.models import (
    AISummary,
    ArticleDiff,
    Bill,
    BillProposer,
    BillVote,
    Law,
    LawHierarchy,
    LawVersion,
    Petition,
    SyncRun,
)
from app.models.enums import BillStatus, DiffSource, ItemType
from app.parsers.amendment import is_boilerplate
from app.parsers.assembly import (
    REVOTE_FAILED,
    AssemblyApiError,
    ParsedBill,
    parse_bill_list,
    parse_member_votes,
    parse_notices,
    parse_passage,
    parse_pending_petitions,
    parse_petition_detail,
    parse_petitions,
    parse_proposers,
    parse_summary,
    parse_vote_totals,
    unwrap,
)
from app.parsers.effective import ArticleSchedule, effective_on
from app.parsers.law_article import parse_law_body
from app.parsers.law_list import parse_law_search
from app.parsers.old_and_new import (
    OldAndNewEntry,
    parse_old_and_new_detail,
    parse_old_and_new_search,
)
from app.redact import redact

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
            self.run.error_message = redact(f"{type(exc).__name__}: {exc}")[:2000]
        elif self.result.failed:
            self.run.status = "partial"
        else:
            self.run.status = "success"
        if self.result.notes:
            self.result.notes = [redact(note) for note in self.result.notes]
            self.run.cursor_state = {"notes": self.result.notes}
        await self.session.commit()
        return False  # 예외를 삼키지 않는다


# --- 법령 ------------------------------------------------------------------

def month_range(year: int, month: int) -> str:
    """`(2026, 9)` → `"20260901~20260930"`. 법제처 efYd 범위 조회 형식."""
    first = date(year, month, 1)
    last_day = calendar.monthrange(year, month)[1]
    return f"{first:%Y%m%d}~{date(year, month, last_day):%Y%m%d}"


FIXTURE_ID_PREFIX = "9"  # 픽스처 법령 ID 대역. 실제 법령ID(0xxxxx)와 겹치지 않게 둔다.


async def live_data_present(session: AsyncSession) -> bool:
    """실데이터가 이미 들어 있는가 — 픽스처를 섞어 넣지 않기 위한 확인.

    픽스처 법령 ID 는 전부 9 로 시작한다. 그 밖의 ID 가 하나라도 있으면 실데이터다.
    """
    found = await session.scalar(
        select(Law.law_id).where(~Law.law_id.startswith(FIXTURE_ID_PREFIX)).limit(1)
    )
    return found is not None


BILL_LOOKBACK_DAYS = 14


def default_bill_since(today: date | None = None) -> date:
    """기본 의안 수집 범위: 최근 2주 발의분 (그사이 접수·회부된 단계 변화도 반영된다)."""
    return (today or today_kst()) - timedelta(days=BILL_LOOKBACK_DAYS)


def default_law_ranges(today: date | None = None) -> list[str]:
    """기본 수집 범위: 이번 달 + 다음 달 시행 법령.

    `efYd` 범위 조회가 지원되므로 한 달치가 **호출 1회**다.
    """
    today = today or today_kst()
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
    """법령 동기화 (`.docs/09_아키텍처설계.md` 2-1절의 [1]~[9]).

    비교표는 법제처 **신구법 API** 로 만든다. 이전 버전 본문은 조회하지 않는다.
    """
    async with run_tracked(session, "law_sync") as tracker:
        result = tracker.result
        # version_id → 그 시행일에 걸린 공포들. 같은 날 시행되는 공포가 여럿일 수 있다
        # (시행예정 1년치 740개 시행일 중 32개, 2026-10-11 실호출).
        touched: dict[int, list[_Promulgation]] = {}
        law_ids: set[str] = set()

        # [1][6][7] 시행일 목록 + 본문(개정문만 추출) + 버전 적재
        for ef_yd in ranges:
            for page in range(1, max_pages + 1):
                payload = await client.search(ef_yd, page=page)
                rows = parse_law_search(payload)
                if not rows:
                    break
                result.fetched += len(rows)
                for row in rows:
                    try:
                        # 세이브포인트: 한 건의 DB 오류가 트랜잭션 전체를 망가뜨리지 않게
                        async with session.begin_nested():
                            await repo.upsert_law(session, row)
                            version = await repo.upsert_law_version(session, row)
                        law_ids.add(row.law_id)
                        promulgations = touched.setdefault(version.id, [])
                        if all(p.serial_no != row.serial_no for p in promulgations):
                            promulgations.append(await _read_body(client, row, result))
                        result.upserted += 1
                    except Exception as exc:  # noqa: BLE001 — 한 건 실패로 배치를 죽이지 않는다
                        result.failed += 1
                        log.warning("법령 적재 실패 %s: %s", row.law_id, exc)
                        await _isolate(session, "law_api", row.law_id, row.raw, exc)
                if len(rows) < 100:
                    break

        # [8] expiry 체인 역채움. 적재 순서와 무관하게 멱등이다.
        for law_id in law_ids:
            await repo.backfill_expiry_dates(session, law_id)

        # [3][4][5] 신구법 → 비교표. 없으면 개정문 원문 폴백.
        index = await old_and_new_index(client, ranges, max_pages, result)
        diff_stats = await _build_all_diffs(session, client, index, touched, result)
        result.notes.append(f"diffs={diff_stats}")

        # [9] 모법-하위법령 매칭
        linked = await repo.link_hierarchy(session)
        result.notes.append(f"hierarchy+={linked}")

        await session.commit()
        return result


async def _isolate(
    session: AsyncSession, source: str, source_id: str | None, raw: object, exc: Exception
) -> None:
    await repo.record_failure(
        session,
        source=source,
        source_id=source_id,
        raw_payload=json.dumps(raw, ensure_ascii=False, default=str),
        error=exc,
    )


@dataclass(slots=True)
class _Promulgation:
    """시행일 목록 한 행 = 공포 1건. 비교표를 만들 때 필요한 것만 들고 있다."""

    serial_no: str | None
    promulgation_no: str | None
    amendment_lines: list[str] = field(default_factory=list)  # 신구법이 없을 때의 폴백
    schedule: ArticleSchedule = field(default_factory=lambda: ArticleSchedule(main=None))


async def _read_body(client: LawClient, row, result: JobResult) -> _Promulgation:
    """[6] 법령 본문 — 개정문(폴백용)과 조문별 시행일만 뽑는다.

    전체 조문은 저장하지 않는다. 본문 조회는 법령 1건당 1회다.
    """
    found = _Promulgation(row.serial_no, row.promulgation_no)
    if not row.serial_no:
        result.notes.append(f"{row.law_id}: 법령일련번호 없음 → 본문 생략")
        return found
    try:
        payload = await client.detail(row.serial_no)
    except FileNotFoundError:
        # 픽스처 모드에서 본문 파일이 없는 경우 — 목록만으로도 서비스는 동작한다.
        result.notes.append(f"{row.serial_no}: 본문 픽스처 없음")
        return found
    body = parse_law_body(payload)
    found.amendment_lines, found.schedule = body.amendment_lines, body.schedule
    return found


# 신구법 목록 매칭 키. 신구법은 '공포 단위'라 공포번호로 잇는다.
_OldAndNewKey = tuple[str, str]


async def old_and_new_index(
    client: LawClient, ranges: list[str], max_pages: int, result: JobResult
) -> dict[_OldAndNewKey, OldAndNewEntry]:
    """[3] 같은 efYd 범위로 신구법 목록을 받아 (법령ID, 공포번호) 로 색인한다.

    주의: 신구법 **목록**에는 이미 시행된(현행) 개정만 있다. 시행예정 범위로 부르면 0건이다
    (2026-10-10 실호출 확인). 시행예정분은 `_build_all_diffs` 가 법령일련번호로 본문을 바로 부른다.
    실패해도 배치는 계속한다 — 비교표 없이 개정문 원문 폴백으로 간다.
    """
    index: dict[_OldAndNewKey, OldAndNewEntry] = {}
    for ef_yd in ranges:
        for page in range(1, max_pages + 1):
            try:
                entries = parse_old_and_new_search(
                    await client.old_and_new_search(ef_yd, page=page)
                )
            except Exception as exc:  # noqa: BLE001
                result.notes.append(f"신구법 목록 실패 {ef_yd} p{page}: {exc}")
                break
            for entry in entries:
                if entry.law_id and entry.promulgation_no:
                    index[(entry.law_id, entry.promulgation_no)] = entry
            if len(entries) < 100:
                break
    return index


async def _build_all_diffs(
    session: AsyncSession,
    client: LawClient,
    index: dict[_OldAndNewKey, OldAndNewEntry],
    touched: dict[int, list[_Promulgation]],
    result: JobResult,
) -> dict[str, int]:
    """[4][5] 버전마다 비교표를 만든다. 반환값은 출처별 버전 수 (+ 좁힌 버전 수 `trimmed`).

    신구법은 공포 단위라 조항마다 시행일이 다르면 그날 바뀌지 않는 조항까지 들어 있다.
    본문의 조문별 시행일로 그 시행일 조항만 남긴다 (`parsers/effective.py`).
    같은 날 시행되는 공포가 여럿이면 각각 좁혀서 이어 붙인다.
    """
    if not touched:
        return {}
    rows = await session.execute(select(LawVersion).where(LawVersion.id.in_(touched)))
    stats: dict[str, int] = {}
    for version in rows.scalars():
        promulgations = touched[version.id]
        parts: list[tuple[str, list]] = []
        raw_lines: list[str] = []
        trimmed = False
        source = "none"
        try:
            for promulgation in promulgations:
                entry = index.get((version.law_id, promulgation.promulgation_no or ""))
                # 목록에 없으면(시행예정분은 늘 없다) 법령일련번호로 바로 부른다.
                # 신구법 본문의 MST 가 법령일련번호와 같다.
                # 시행예정 샘플 20건 중 17건이 이 경로로 비교표를 받았다
                # (빠진 3건은 제정 · 타법개정).
                seq = entry.seq if entry is not None else promulgation.serial_no
                detail = None
                if seq:
                    try:
                        detail = parse_old_and_new_detail(await client.old_and_new_detail(seq))
                    except FileNotFoundError:
                        detail = None  # 픽스처 모드 — 그 일련번호의 신구법 파일이 없다
                if detail is not None and detail.exists:
                    kept = effective_on(
                        detail.articles, version.effective_date, promulgation.schedule
                    )
                    trimmed = trimmed or len(kept) < len(detail.articles)
                    parts.append((seq, kept))
                else:
                    raw_lines.extend(promulgation.amendment_lines)
            async with session.begin_nested():
                if parts:
                    await repo.replace_diffs_from_api(session, version, parts)
                    source = DiffSource.api.value
                elif raw_lines:
                    await repo.replace_diffs_from_raw(session, version, raw_lines)
                    source = DiffSource.raw.value
        except Exception as exc:  # noqa: BLE001 — 해당 건만 격리
            result.failed += 1
            log.warning("비교표 실패 %s: %s", version.law_id, exc)
            serials = [p.serial_no for p in promulgations]
            await _isolate(session, "law_api", version.law_id, {"serials": serials}, exc)
            source = "failed"
        stats[source] = stats.get(source, 0) + 1
        if trimmed and source == DiffSource.api.value:
            stats["trimmed"] = stats.get("trimmed", 0) + 1
    return stats


# --- 의안 ------------------------------------------------------------------

async def bill_sync(
    session: AsyncSession,
    client: AssemblyClient,
    since: date | None = None,
    *,
    page_size: int = 1000,
    max_pages: int = 30,
) -> JobResult:
    """의안 동기화.

    목록 API 에 발의일 필터가 없다(파라미터를 넣어도 무시된다). 대신 발의일 내림차순이라
    `since` 보다 오래된 건이 나오는 페이지에서 멈춘다. `since` 가 없으면 끝까지 돈다(백필).

    제안이유·발의자 명단은 의안마다 따로 부른다 — **아직 없는 의안만** 부르므로
    매일 배치의 추가 호출은 그날 새로 들어온 의안 수 × 2 정도다.
    """
    async with run_tracked(session, "bill_sync") as tracker:
        result = tracker.result
        bills = []
        for page in range(1, max_pages + 1):
            try:
                rows = parse_bill_list(await client.bills(p_index=page, p_size=page_size))
            except AssemblyApiError as exc:
                if not exc.is_no_data:
                    raise
                break  # '해당 데이터 없음'은 장애가 아니다 — 마지막 페이지를 넘겼다.
            bills.extend(b for b in rows if since is None or b.propose_date >= since)
            if len(rows) < page_size or (since and rows and rows[-1].propose_date < since):
                break

        result.fetched = len(bills)
        reasons = proposers = 0
        for parsed in bills:
            if not await _store_bill(session, parsed, result):
                continue
            try:
                reasons += await _fill_reason(session, client, parsed.bill_id)
                proposers += await _fill_proposers(session, client, parsed)
            except Exception as exc:  # noqa: BLE001 — 부가 정보 실패로 의안 자체를 버리지 않는다
                log.warning("의안 부가정보 실패 %s: %s", parsed.bill_id, exc)
                result.notes.append(f"부가정보 실패 {parsed.bill_id}: {exc}")

        result.notes.append(f"제안이유+={reasons} 발의자+={proposers}")
        await session.commit()
        return result


async def _store_bill(session: AsyncSession, parsed: ParsedBill, result: JobResult) -> bool:
    """의안 하나를 넣는다. 실패는 격리하고 False."""
    try:
        async with session.begin_nested():
            await repo.upsert_bill(session, parsed)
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
        return False
    result.upserted += 1
    return True


async def _fill_reason(session: AsyncSession, client: AssemblyClient, bill_id: str) -> int:
    bill = await session.get(Bill, bill_id)
    if bill is None or bill.proposal_reason or not bill.bill_no:
        return 0
    try:
        text = parse_summary(await client.summary(bill.bill_no))
    except AssemblyApiError as exc:
        if exc.is_no_data:
            return 0  # 막 접수된 의안은 아직 제안이유가 없다 — 다음 배치에서 다시 본다.
        raise
    await repo.set_proposal_reason(session, bill_id, text)
    return 1 if text else 0


async def _fill_proposers(
    session: AsyncSession, client: AssemblyClient, parsed: ParsedBill
) -> int:
    if not parsed.by_members:
        return 0  # 정부·위원장 제출은 명단이 없다. 목록의 PROPOSER 표기로 보여준다.
    exists = await session.scalar(
        select(func.count()).select_from(BillProposer).where(BillProposer.bill_id == parsed.bill_id)
    )
    if exists:
        return 0
    try:
        rows = parse_proposers(await client.proposers(parsed.bill_id))
    except AssemblyApiError as exc:
        if exc.is_no_data:
            return 0
        raise
    return await repo.upsert_proposers(session, rows)


async def _all_rows(fetch, parse, *, page_size: int = 1000, max_pages: int = 20) -> list:
    """목록 API 를 끝까지 넘긴다. '해당 데이터 없음'(INFO-200)은 빈 쪽이다."""
    out: list = []
    for page in range(1, max_pages + 1):
        try:
            payload = await fetch(p_index=page, p_size=page_size)
            raw_rows = len(unwrap(payload).rows)
        except AssemblyApiError as exc:
            if not exc.is_no_data:
                raise
            break
        out.extend(parse(payload))
        if raw_rows < page_size:
            break
    return out


async def _chunked_scalars(session: AsyncSession, stmt_for, ids: list[str], size: int = 1000):
    rows: list = []
    for i in range(0, len(ids), size):
        rows.extend((await session.execute(stmt_for(ids[i : i + size]))).all())
    return rows


# 바뀌었는지 비교하는 칸. 상태가 맨 앞 — 상태가 바뀐 의안만 이력(bill_status_log)을 남긴다.
_REFRESH_FIELDS = (
    "status", "raw_proc_result", "proc_date", "committee",
    "committee_date", "committee_present_date", "committee_proc_date", "committee_result",
    "law_submit_date", "law_present_date", "law_proc_date", "law_result",
)
REFRESH_CHUNK = 1000


async def bill_refresh(session: AsyncSession, client: AssemblyClient) -> JobResult:
    """의안 전체의 심사 단계 · 처리 결과를 매일 맞춘다.

    `bill_sync` 는 최근 2주 발의분만 다시 보므로, 그 전 의안이 위원회에 오르거나 통과돼도 모른다.
    대수 전체 목록(1,000건씩 24번, 10초 남짓)을 받아 DB 와 다른 의안만 고친다.
    제안이유 · 명단은 부르지 않는다. 처음 보는 의안이면 새로 넣는다.
    """
    async with run_tracked(session, "bill_refresh") as tracker:
        result = tracker.result
        # 넘기는 사이 새 의안이 끼면 쪽 경계의 의안이 두 번 온다 — 하나로 모은다
        rows = {b.bill_id: b for b in await _all_rows(client.bills, parse_bill_list, max_pages=60)}
        result.fetched = len(rows)
        columns = [getattr(Bill, name) for name in _REFRESH_FIELDS]
        known = {
            row[0]: tuple(row[1:])
            for row in await _chunked_scalars(
                session,
                lambda ids: select(Bill.bill_id, *columns).where(Bill.bill_id.in_(ids)),
                list(rows),
            )
        }
        added = moved = 0
        same_status: list[ParsedBill] = []
        for bill_id, parsed in rows.items():
            current = known.get(bill_id)
            if current == tuple(getattr(parsed, name) for name in _REFRESH_FIELDS):
                continue
            if current is not None and current[0] == parsed.status:
                same_status.append(parsed)
            elif await _store_bill(session, parsed, result):
                added += current is None
                moved += current is not None
        for i in range(0, len(same_status), REFRESH_CHUNK):
            chunk = same_status[i : i + REFRESH_CHUNK]
            await session.execute(
                update(Bill), [{"bill_id": p.bill_id, **repo.bill_values(p)} for p in chunk]
            )
            result.upserted += len(chunk)
        result.notes.append(
            f"상태 변경 {moved} · 단계만 변경 {len(same_status)} · 새 의안 {added}"
        )
        await session.commit()
        return result


# 한 번에 같이 부르는 수. 통과 법안 1,774건을 처음 채울 때 30초쯤 걸린다.
PASSAGE_BATCH = 4


async def passage_sync(session: AsyncSession, client: AssemblyClient) -> JobResult:
    """통과 법안의 그 뒤 — 재표결 · 정부 이송 · 공포.

    공포됐거나 재표결에서 부결된 의안은 끝난 것이라 다시 부르지 않는다(정부 이송일이 빈 것만 다시
    채운다). 남는 것은 최근 통과분과 재의 요구 뒤 표결하지 않은 몇십 건뿐이다. 목록 API 는 첫 표결
    결과만 주므로('원안가결'), 의결일이 처리일보다 늦으면 다시 표결한 것으로 본다.
    """
    async with run_tracked(session, "passage_sync") as tracker:
        result = tracker.result
        todo = (
            await session.execute(
                select(
                    Bill.bill_id, Bill.bill_no, Bill.proc_date,
                    Bill.gov_transfer_date, Bill.revote_date,
                )
                .where(
                    Bill.status == BillStatus.passed,
                    Bill.bill_no.is_not(None),
                    Bill.promulgation_date.is_(None),
                    or_(
                        Bill.revote_result.is_distinct_from(REVOTE_FAILED),
                        Bill.gov_transfer_date.is_(None),
                    ),
                )
                .order_by(Bill.proc_date.desc().nulls_last(), Bill.bill_id)
            )
        ).all()
        promulgated = rejected = strikes = 0
        for i in range(0, len(todo), PASSAGE_BATCH):
            batch = todo[i : i + PASSAGE_BATCH]
            answers = await asyncio.gather(
                *(_fetch(client.passage(row.bill_no), parse_passage) for row in batch)
            )
            changes = []
            for row, (found, error) in zip(batch, answers, strict=True):
                if error is not None:
                    result.failed += 1
                    strikes += 1
                    log.warning("통과 뒤 경과 실패 %s: %s", row.bill_no, error)
                    continue
                strikes = 0
                if found is None:
                    continue
                result.fetched += 1
                revoted = bool(
                    found.plenary_date and row.proc_date and found.plenary_date > row.proc_date
                )
                revote_date = found.plenary_date if revoted else None
                if (
                    found.promulgation_date is None
                    and found.gov_transfer_date == row.gov_transfer_date
                    and revote_date == row.revote_date
                ):
                    continue
                promulgated += found.promulgation_date is not None
                rejected += revoted and found.plenary_result == REVOTE_FAILED
                changes.append(
                    {
                        "bill_id": row.bill_id,
                        "revote_date": revote_date,
                        "revote_result": found.plenary_result if revoted else None,
                        "gov_transfer_date": found.gov_transfer_date,
                        "promulgation_date": found.promulgation_date,
                        "promulgation_no": found.promulgation_no,
                        "promulgated_law": found.promulgated_law,
                    }
                )
            if changes:
                await session.execute(update(Bill), changes)
                result.upserted += len(changes)
            if strikes >= MAX_STRIKES:
                result.notes.append(f"{strikes}회 연속 실패 — 나머지는 다음 배치")
                break
        await session.commit()
        result.notes.append(
            f"공포 +{promulgated} · 재표결 부결 +{rejected} · 공포 기록 없음 "
            f"{len(todo) - promulgated - rejected}"
        )
        return result


async def notice_sync(
    session: AsyncSession, client: AssemblyClient, *, today: date | None = None
) -> JobResult:
    """진행중 입법예고 — 의견 마감일을 의안에 적는다.

    목록은 수백 건이라 매일 전부 받는다. 마감이 지난 의안은 목록에서 빠지지만 마감일은 남겨
    '언제까지 받았는지' 보여 준다. 마감 전인데 목록에서 사라졌으면(철회 등) 지운다.
    """
    today = today or today_kst()
    async with run_tracked(session, "notice_sync") as tracker:
        result = tracker.result
        ends = {n.bill_id: n.end_date for n in await _all_rows(client.notices, parse_notices)}
        result.fetched = len(ends)
        known = dict(
            await _chunked_scalars(
                session,
                lambda ids: select(Bill.bill_id, Bill.notice_end_date).where(Bill.bill_id.in_(ids)),
                list(ends),
            )
        )
        for bill_id, current in known.items():
            if current != ends[bill_id]:
                await session.execute(
                    update(Bill)
                    .where(Bill.bill_id == bill_id)
                    .values(notice_end_date=ends[bill_id])
                )
                result.upserted += 1
        cleared = 0
        if ends:  # 빈 목록은 API 이상일 수 있다 — 그걸 근거로 지우지 않는다
            gone = await session.execute(
                update(Bill)
                .where(Bill.notice_end_date >= today, Bill.bill_id.not_in(list(ends)))
                .values(notice_end_date=None)
            )
            cleared = gone.rowcount
        result.notes.append(
            f"의견 접수 중 {len(known)} · 없는 의안 {len(ends) - len(known)} · 취소 {cleared}"
        )
        await session.commit()
        return result


# 하루에 받는 의원별 표결 의안 수. 대수 전체(약 2천 건)는 일주일쯤에 걸쳐 채워진다.
VOTE_MEMBER_BUDGET = 300
# 건별 호출이 연달아 이만큼 실패하면 멈춘다 — API 가 죽었을 때 건마다 재시도 대기(최대 6분)를
# 쌓지 않게. 남은 건은 다음 배치가 이어 받는다.
MAX_STRIKES = 3


async def _fetch(coro, parse) -> tuple[Any, BaseException | None]:
    """건별 호출 → (파싱 결과, 오류). '데이터 없음'(INFO-200)은 (None, None) — 장애가 아니다.

    국회 API 는 오류도 HTTP 200 으로 주고 파서(unwrap)에서야 드러나므로 파싱까지 여기서 한다.
    """
    try:
        return parse(await coro), None
    except AssemblyApiError as exc:
        return None, (None if exc.is_no_data else exc)
    except Exception as exc:  # noqa: BLE001 — 한 건 실패로 잡 전체를 죽이지 않는다
        return None, exc


# 이날 이후 본회의에서 표결한 법안은 언제 발의됐든 요약한다 (그 전 표결분은 채우지 않는다).
# 웹 lib/bill-progress.ts 의 AI_SINCE 와 같은 날 — 화면에 "언제부터" 를 이 날짜로 적는다.
VOTE_SUMMARY_SINCE = date(2026, 12, 25)


async def _fill_voted_reasons(session: AsyncSession, client: AssemblyClient) -> int:
    """오래전에 발의돼 이제 표결된 법안의 제안이유(요약 재료). bill_sync 는 최근 발의분만 받는다."""
    todo = await session.scalars(
        select(BillVote.bill_id)
        .join(Bill, Bill.bill_id == BillVote.bill_id)
        .where(BillVote.vote_date >= VOTE_SUMMARY_SINCE, Bill.proposal_reason.is_(None))
    )
    filled = 0
    for bill_id in todo.all():
        try:
            filled += await _fill_reason(session, client, bill_id)
        except Exception as exc:  # noqa: BLE001 — 부가 정보. 다음 배치에서 다시 본다
            log.warning("표결 법안 제안이유 실패 %s: %s", bill_id, exc)
    await session.commit()
    return filled


async def vote_sync(
    session: AsyncSession, client: AssemblyClient, *, member_budget: int = VOTE_MEMBER_BUDGET
) -> JobResult:
    """본회의 표결 — 의안별 합계 전부 + 의원별 표결(아직 없는 의안만, 최근 표결부터).

    합계 목록에는 의사일정 변경 동의 · 결산 · 임명동의 같은 안건도 섞여 있다. 이 서비스가
    가진 의안(bills)의 표결만 담는다 — bill_refresh 를 먼저 돌려야 새 의안이 빠지지 않는다.
    """
    async with run_tracked(session, "vote_sync") as tracker:
        result = tracker.result
        totals = await _all_rows(client.votes, parse_vote_totals)
        result.fetched = len(totals)
        ids = [t.bill_id for t in totals]
        bills = {
            row[0]
            for row in await _chunked_scalars(
                session, lambda chunk: select(Bill.bill_id).where(Bill.bill_id.in_(chunk)), ids
            )
        }
        stored = {
            row[0]: tuple(row[1:])
            for row in await _chunked_scalars(
                session,
                lambda chunk: select(
                    BillVote.bill_id,
                    BillVote.vote_date,
                    BillVote.member_total,
                    BillVote.vote_total,
                    BillVote.yes,
                    BillVote.no,
                    BillVote.abstain,
                ).where(BillVote.bill_id.in_(chunk)),
                ids,
            )
        }
        changed = [
            t
            for t in totals
            if t.bill_id in bills
            and stored.get(t.bill_id)
            != (t.vote_date, t.member_total, t.vote_total, t.yes, t.no, t.abstain)
        ]
        await repo.upsert_vote_totals(session, changed)
        result.upserted = len(changed)
        await session.commit()

        todo = (
            await session.execute(
                select(BillVote.bill_id)
                .where(BillVote.member_ids.is_(None))
                .order_by(BillVote.vote_date.desc().nulls_last(), BillVote.bill_id)
            )
        ).scalars().all()
        cache: dict[str, int] = {}
        filled = strikes = 0
        for bill_id in todo[:member_budget]:
            rows, error = await _fetch(client.member_votes(bill_id), parse_member_votes)
            if error is not None:
                result.failed += 1
                strikes += 1
                log.warning("의원별 표결 실패 %s: %s", bill_id, error)
                if strikes >= MAX_STRIKES:
                    result.notes.append(f"의원별 표결 {strikes}회 연속 실패 — 나머지는 다음 배치")
                    break
                continue
            strikes = 0
            # 데이터 없음 — 전자투표 기록이 없다(이의 없음 가결 등). 다음 배치에서 다시 본다.
            if not rows:
                continue
            async with session.begin_nested():
                await repo.set_member_votes(session, bill_id, rows, cache)
            filled += 1
            if filled % 50 == 0:
                await session.commit()
        await session.commit()
        if reasons := await _fill_voted_reasons(session, client):
            result.notes.append(f"표결 법안 제안이유 +{reasons}")
        result.notes.append(
            f"표결 {len(bills & set(ids))}건(다른 안건 {len(set(ids) - bills)}건 제외) · "
            f"의원별 +{filled} · 남은 {max(len(todo) - filled, 0)}"
        )
        return result


# 처리된 청원의 결과를 받는 하루 상한(상세는 청원마다 1회 호출).
PETITION_DETAIL_BUDGET = 200


async def petition_sync(
    session: AsyncSession,
    client: AssemblyClient,
    *,
    detail_budget: int = PETITION_DETAIL_BUDGET,
) -> JobResult:
    """청원 — 접수목록(동의 수 포함) 전부 + 계류현황 → 심사 중 / 처리 완료.

    계류현황에서 빠진 청원은 처리된 것이다. 결과(본회의불부의 · 채택 …)는 상세에서 받는다.
    동의를 모으는 중인 국민동의청원은 Open API 가 없어 다루지 않는다.
    """
    async with run_tracked(session, "petition_sync") as tracker:
        result = tracker.result
        petitions = await _all_rows(client.petitions, parse_petitions)
        pending = {p.petition_id: p for p in await _all_rows(
            client.petitions_pending, parse_pending_petitions
        )}
        result.fetched = len(petitions)
        for row in petitions:
            try:
                async with session.begin_nested():
                    await repo.upsert_petition(session, row, pending.get(row.petition_id))
                result.upserted += 1
            except Exception as exc:  # noqa: BLE001
                result.failed += 1
                log.warning("청원 적재 실패 %s: %s", row.petition_id, exc)
        await session.commit()

        todo = (
            await session.execute(
                select(Petition.petition_id)
                .where(~Petition.pending, ~Petition.detail_loaded)
                .order_by(Petition.received_date.desc())
                .limit(detail_budget)
            )
        ).scalars().all()
        details = strikes = 0
        for petition_id in todo:
            detail, error = await _fetch(client.petition_detail(petition_id), parse_petition_detail)
            if error is not None:
                result.failed += 1
                strikes += 1
                result.notes.append(f"청원 상세 실패 {petition_id}: {error}")
                if strikes >= MAX_STRIKES:
                    break
                continue
            strikes = 0
            if detail is not None:
                await repo.apply_petition_detail(session, detail)
                details += 1
        await session.commit()
        result.notes.append(f"심사 중 {len(pending)} · 처리결과 +{details}")
        return result


# --- AI 요약 ---------------------------------------------------------------

async def ai_summary(
    session: AsyncSession,
    summarizer: Summarizer,
    *,
    prompt_version: str,
    model: str,
    law_budget: int | None = None,
    bill_budget: int | None = None,
    bill_since: date | None = None,
    today: date | None = None,
    resummarize_since: date | None = None,
) -> JobResult:
    """신규 항목만 요약하고 캐싱한다. 사용자 요청 시에는 절대 호출되지 않는다.

    순서는 `curation.summary_rank` — 오늘 피드 위쪽부터. 예산(budget)은 AI 를 실제로 부른 횟수로,
    무료 한도(Gemini 하루 20건)를 법령 15 + 법안 5 처럼 나눠 쓰기 위한 것이다(None = 제한 없음).
    공급자가 일일 한도 소진을 알리면(`exhausted`) 그 자리에서 멈춘다.

    `resummarize_since`: 프롬프트 버전이 올라가도 이 날짜 이전 시행·발의분은 이전 버전 요약이
    있으면 다시 만들지 않는다(요약이 아예 없는 것은 만든다). 수천 건 전량 재생성 방지.
    """
    async with run_tracked(session, "ai_summary") as tracker:
        result = tracker.result
        rows = await session.execute(
            select(AISummary.target_type, AISummary.target_id, AISummary.prompt_version)
        )
        existing: set[tuple[ItemType, str]] = set()  # 현재 버전 요약이 있는 대상
        any_version: set[tuple[ItemType, str]] = set()  # 어떤 버전이든 요약이 있는 대상
        for target_type, target_id, version_tag in rows:
            any_version.add((target_type, target_id))
            if version_tag == prompt_version:
                existing.add((target_type, target_id))

        def done(key: tuple[ItemType, str], when: date | None) -> bool:
            if key in existing:
                return True
            if resummarize_since is None or when is None or when >= resummarize_since:
                return False
            return key in any_version  # 기준일 이전은 옛 버전이라도 있으면 그대로 둔다

        calls = 0
        for version, law in await prioritized_laws(session, today or today_kst()):
            if law_budget is not None and calls >= law_budget:
                break
            if done((ItemType.law, law.law_id), version.effective_date):
                continue
            ctx = await _law_context(session, version, law)
            if not ctx.has_material:
                continue  # 재료가 없으면 AI 를 부르지 않는다 (예산도 쓰지 않음)
            calls += 1
            result.fetched += 1
            if await _store(session, summarizer, ctx, model, prompt_version):
                result.upserted += 1
                # 건별 커밋 — AI 호출은 돈이다. 수천 건 백필이 끝에서 죽어도
                # 그때까지 만든 요약은 남고, 같은 명령으로 이어서 돌리면 된다.
                await session.commit()
            if _exhausted(summarizer):
                break
        result.notes.append(f"법령 요약 시도 {calls}건")

        calls = 0
        for ctx in await _bill_contexts(session, bill_since):
            if _exhausted(summarizer) or (bill_budget is not None and calls >= bill_budget):
                break
            if done((ItemType.bill, ctx.target_id), ctx.propose_date) or not ctx.has_material:
                continue
            calls += 1
            result.fetched += 1
            if await _store(session, summarizer, ctx, model, prompt_version):
                result.upserted += 1
                await session.commit()  # 법령 쪽과 같은 이유
        result.notes.append(f"법안 요약 시도 {calls}건")
        if _exhausted(summarizer):
            result.notes.append("AI 일일 한도 소진 — 나머지는 다음 배치에서")

        await session.commit()
        return result


def _exhausted(summarizer: Summarizer) -> bool:
    return bool(getattr(summarizer, "exhausted", False))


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
    # 대상당 요약은 하나만 둔다. 조회 쿼리가 버전 조건 없이 LEFT JOIN 하므로
    # 이전 버전이 남으면 목록에 같은 항목이 두 번 뜬다. 새 요약이 생긴 뒤에만 지운다.
    await session.execute(
        delete(AISummary).where(
            AISummary.target_type == ctx.target_type, AISummary.target_id == ctx.target_id
        )
    )
    session.add(
        AISummary(
            target_type=ctx.target_type,
            target_id=ctx.target_id,
            easy_name=summary.easy_name,
            one_liner=summary.one_liner,
            summary=summary.summary,
            model=summary.model or model,
            prompt_version=summary.prompt_version or prompt_version,
            impact=summary.impact,
            concerns=summary.concerns,
            keywords=",".join(summary.keywords) or None,
        )
    )
    await session.flush()
    return True


async def prioritized_laws(
    session: AsyncSession, today: date
) -> list[tuple[LawVersion, Law]]:
    """현행 버전을 요약 순서대로 (`curation.summary_rank`). 쿼리 3회, 정렬은 파이썬에서."""
    rows = (
        await session.execute(
            select(LawVersion, Law)
            .join(Law, Law.law_id == LawVersion.law_id)
            .where(LawVersion.is_current.is_(True))
        )
    ).all()
    counts = dict(
        (
            await session.execute(
                select(ArticleDiff.law_version_id, func.count()).group_by(
                    ArticleDiff.law_version_id
                )
            )
        ).all()
    )
    effective_by_law = {law.law_id: version.effective_date for version, law in rows}
    parents = (
        await session.execute(select(LawHierarchy.child_law_id, LawHierarchy.parent_law_id))
    ).all()
    folded = {
        child
        for child, parent in parents
        if parent in effective_by_law and effective_by_law[parent] == effective_by_law.get(child)
    }

    def rank(row: tuple[LawVersion, Law]) -> tuple:
        version, law = row
        return summary_rank(
            effective=version.effective_date,
            today=today,
            name=law.name,
            law_type=law.law_type,
            revision_type=version.revision_type.value if version.revision_type else None,
            change_count=counts.get(version.id, 0),
            folded_under_parent=law.law_id in folded,
        )

    return sorted(rows, key=rank)


async def law_contexts(session: AsyncSession, limit: int) -> list[SummaryContext]:
    """요약 재료 목록 (검수 도구용) — 요약 배치와 같은 순서."""
    rows = (await prioritized_laws(session, today_kst()))[:limit]
    return [await _law_context(session, version, law) for version, law in rows]


async def _law_context(session: AsyncSession, version: LawVersion, law: Law) -> SummaryContext:
    diffs, raw_clauses = await _diff_material(session, version.id)
    # 공포문에는 법령명만 적힌 줄이 있다. 이름은 이미 프롬프트 머리에 들어가므로 재료가 아니다
    # (이것까지 걸러서 비면 has_material=False → 요약을 건너뛴다. 지어내는 것보다 낫다).
    raw_clauses = [c for c in raw_clauses if c.strip() != law.name.strip()]
    return SummaryContext(
        target_type=ItemType.law,
        target_id=law.law_id,
        official_name=law.name,
        short_name=law.short_name,
        law_kind=law.law_type,
        parent_law=await _parent_law_label(session, law.law_id),
        revision_type=version.revision_type.value if version.revision_type else None,
        dept_name=law.dept_name,
        effective_date=version.effective_date,
        diffs=diffs,
        raw_clauses=raw_clauses,
    )


# 부칙 헤더("부칙", "부칙 <제21587호>")와 표준 시행 문구. 시행일은 원본값으로 별도
# 표시되므로 AI 재료가 아니다 — 남겨 두면 모델이 "공포 후 6개월 뒤 시행" 같은
# 금지된 문장을 쓰거나, 이것뿐인 제정법에서 내용 없는 요약을 지어낸다.
# 경과조치처럼 내용이 있는 부칙 조항은 걸리지 않는다.
_BUCHIK_HEADER = re.compile(r"부칙(\s*<[^>]*>)?$")
_COMMENCEMENT = re.compile(r"이\s*(법|영|규칙)은\s.*시행한다")


def is_ai_noise(clause: str) -> bool:
    """AI 요약 재료에서 뺄 줄인지 (공포문 판정 `is_boilerplate` 와 별개의 추가 필터)."""
    text = clause.strip()
    return bool(_BUCHIK_HEADER.fullmatch(text)) or bool(_COMMENCEMENT.match(text))


async def _diff_material(
    session: AsyncSession, version_id: int
) -> tuple[list[DiffPair], list[str]]:
    """비교표(api) 는 전/후 대비로, 폴백(raw) 은 개정문 원문으로 AI 에 넘긴다."""
    rows = await session.execute(
        select(ArticleDiff)
        .where(ArticleDiff.law_version_id == version_id)
        .order_by(ArticleDiff.ordering)
    )
    diffs: list[DiffPair] = []
    raw_clauses: list[str] = []
    for d in rows.scalars():
        if d.source is DiffSource.raw:
            if d.raw_clause and not is_boilerplate(d.raw_clause) and not is_ai_noise(d.raw_clause):
                raw_clauses.append(d.raw_clause)
        else:
            diffs.append(
                DiffPair(article_label=d.article_no, before=d.before_text, after=d.after_text)
            )
    return diffs, raw_clauses


async def _parent_law_label(session: AsyncSession, law_id: str) -> str | None:
    """하위법령이면 모법 맥락 한 줄 — `자동차관리법 (2026-09-21 시행)`."""
    row = (
        await session.execute(
            select(Law.name, func.max(LawVersion.effective_date))
            .join(LawHierarchy, LawHierarchy.parent_law_id == Law.law_id)
            .join(LawVersion, LawVersion.law_id == Law.law_id)
            .where(LawHierarchy.child_law_id == law_id)
            .group_by(Law.name)
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    name, effective = row
    return f"{name} ({effective:%Y-%m-%d} 시행)" if effective else name


async def _bill_contexts(session: AsyncSession, since: date | None) -> list[SummaryContext]:
    """최신 발의순. 제안이유가 있는 것만 (없으면 요약할 근거가 없다).

    `since` 이전 의안은 요약하지 않는다 — 22대 전체(2만 건)를 다 요약할 이유가 없다.
    다만 새로 본회의 표결을 한 법안은 오래전에 발의됐어도 요약한다(VOTE_SUMMARY_SINCE).
    """
    stmt = select(Bill).where(Bill.proposal_reason.is_not(None))
    if since is not None:
        voted = select(BillVote.bill_id).where(BillVote.vote_date >= VOTE_SUMMARY_SINCE)
        stmt = stmt.where(or_(Bill.propose_date >= since, Bill.bill_id.in_(voted)))
    rows = await session.execute(stmt.order_by(Bill.propose_date.desc(), Bill.bill_no.desc()))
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
