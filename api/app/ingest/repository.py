"""적재 로직.

절대 규칙 3가지 (`docs/00_최종정리.md` 6절):
  1. 덮어쓰기 금지 — 개정 시 새 버전 row 추가
  2. 날짜는 DATE 타입 (파서에서 이미 변환됨)
  3. AI 생성물과 사실 데이터 테이블 분리
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ArticleDiff,
    Bill,
    BillProposer,
    BillStatusLog,
    IngestFailure,
    Law,
    LawVersion,
)
from app.models.enums import ChangeType
from app.models.law import DIFF_MIN_CONFIDENCE
from app.parsers.amendment import (
    AmendmentTarget,
    AmendOp,
    format_article_label,
    parse_amendment,
)
from app.parsers.assembly import ParsedBill, ParsedProposer
from app.parsers.law_article import ParsedArticle, extract_paragraph
from app.parsers.law_list import ParsedLawRow

# --- 법령 ------------------------------------------------------------------

async def upsert_law(session: AsyncSession, row: ParsedLawRow) -> None:
    """법령 마스터. 이름·부처는 최신 버전 기준으로 갱신한다(버전 이력이 아니라 마스터)."""
    stmt = (
        pg_insert(Law)
        .values(
            law_id=row.law_id,
            name=row.name,
            short_name=row.short_name,
            law_type=row.law_type,
            dept_code=row.dept_code,
            dept_name=row.dept_name,
            detail_url=row.detail_url,
        )
        .on_conflict_do_update(
            index_elements=[Law.law_id],
            set_={
                "name": row.name,
                "short_name": row.short_name,
                "law_type": row.law_type,
                "dept_code": row.dept_code,
                "dept_name": row.dept_name,
                "detail_url": row.detail_url,
            },
        )
    )
    await session.execute(stmt)


async def upsert_law_version(session: AsyncSession, row: ParsedLawRow) -> LawVersion:
    """버전 이력. **덮어쓰기 금지** — 같은 (law_id, effective_date) 면 아무것도 하지 않는다.

    단, serial_no/is_current 처럼 나중에 확정되는 값은 비어 있을 때만 채운다.
    """
    stmt = (
        pg_insert(LawVersion)
        .values(
            law_id=row.law_id,
            serial_no=row.serial_no,
            effective_date=row.effective_date,
            promulgation_date=row.promulgation_date,
            promulgation_no=row.promulgation_no,
            revision_type=row.revision_type,
            is_current=row.is_current,
            raw_payload=row.raw,
        )
        .on_conflict_do_nothing(constraint="uq_law_version")
    )
    await session.execute(stmt)

    result = await session.execute(
        select(LawVersion).where(
            LawVersion.law_id == row.law_id,
            LawVersion.effective_date == row.effective_date,
        )
    )
    return result.scalar_one()


async def backfill_expiry_dates(session: AsyncSession, law_id: str) -> int:
    """`expiry_date` 역채움 — 빠뜨리기 쉬운 지점이라 전용 함수로 분리했다.

    한 법령의 모든 버전을 시행일 순으로 세워 체인 전체를 다시 계산한다.
    "직전 버전만 갱신" 방식은 백필이 시간 역순으로 들어올 때 깨지므로 쓰지 않는다.
    이 함수는 멱등이며 적재 순서와 무관하다.
    """
    result = await session.execute(
        select(LawVersion)
        .where(LawVersion.law_id == law_id)
        .order_by(LawVersion.effective_date.asc())
    )
    versions = list(result.scalars())

    changed = 0
    for current, nxt in zip(versions, versions[1:] + [None], strict=True):
        expiry = None if nxt is None else nxt.effective_date - timedelta(days=1)
        if current.expiry_date != expiry:
            current.expiry_date = expiry
            changed += 1
        # 체인의 마지막만 현행이다.
        is_current = nxt is None
        if current.is_current != is_current:
            current.is_current = is_current
            changed += 1
    await session.flush()
    return changed


# 조문 맵: (조문번호, 가지번호) → 조문. DB가 아니라 아카이브의 본문을 파싱해 만든다.
ArticleMap = dict[tuple[str, str], ParsedArticle]

# 위치는 특정했지만 전/후 본문을 다 확보하지 못한 행. 비교표 노출 기준 미만이다.
_LOCATED_ONLY = 0.3
assert _LOCATED_ONLY < DIFF_MIN_CONFIDENCE


def article_map(articles: list[ParsedArticle]) -> ArticleMap:
    return {(a.article_no, a.article_sub_no or ""): a for a in articles}


async def previous_version(session: AsyncSession, version: LawVersion) -> LawVersion | None:
    result = await session.execute(
        select(LawVersion)
        .where(
            LawVersion.law_id == version.law_id,
            LawVersion.effective_date < version.effective_date,
        )
        .order_by(LawVersion.effective_date.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def build_article_diffs(
    session: AsyncSession,
    version: LawVersion,
    amendment_lines: list[str],
    *,
    after: ArticleMap | None,
    before: ArticleMap | None,
) -> list[ArticleDiff]:
    """개정 전/후 비교표 생성 — 이 서비스의 시그니처.

    국가법령정보센터에서는 사용자가 두 버전을 직접 열어 비교해야 한다.
    우리는 이전 버전 본문을 함께 조회해 자동으로 만든다(신구조문대비표를 직접 만드는 셈).
    `before` 가 None 이면 이전 버전 본문을 확보하지 못한 것이다.

    실패는 정상 경로이며, 어느 경우든 개정문 원문(raw_clause)은 남긴다:
      · 개정문 패턴 미매칭          → confidence 0.00
      · 이전 버전 본문 없음 등       → confidence 0.30 (비교표 숨김)
      · 위치 특정 + 전/후 본문 확보  → confidence 1.00
    """
    await session.execute(delete(ArticleDiff).where(ArticleDiff.law_version_id == version.id))

    diffs: list[ArticleDiff] = []
    seen: set[str] = set()

    for ordering, target in enumerate(parse_amendment(amendment_lines)):
        label = (
            format_article_label(target.article_no, target.article_sub_no, target.paragraph_no)
            if target.article_no
            else f"개정문 {ordering + 1}"
        )
        if label in seen:
            continue
        seen.add(label)

        diff = ArticleDiff(
            law_version_id=version.id,
            article_no=label,
            change_type=_change_type(target.op),
            raw_clause=target.clause,
            parse_confidence=0.0,
            ordering=ordering,
        )

        if target.matched and target.article_no:
            key = (target.article_no, target.article_sub_no)
            source = (after or {}).get(key) or (before or {}).get(key)
            diff.article_title = source.title if source else None
            diff.before_text, diff.after_text = _resolve_texts(target, before or {}, after or {})
            complete = before is not None and _has_required_texts(diff)
            diff.parse_confidence = 1.0 if complete else _LOCATED_ONLY

        session.add(diff)
        diffs.append(diff)

    await session.flush()
    return diffs


def _change_type(op: AmendOp) -> ChangeType:
    if op is AmendOp.insert_article:
        return ChangeType.insert
    if op is AmendOp.delete_article:
        return ChangeType.delete
    return ChangeType.amend


def _has_required_texts(diff: ArticleDiff) -> bool:
    """`chk_diff_text` 제약과 같은 규칙. 이걸 만족해야 비교표로 노출할 수 있다."""
    if diff.change_type is ChangeType.insert:
        return diff.before_text is None and diff.after_text is not None
    if diff.change_type is ChangeType.delete:
        return diff.before_text is not None and diff.after_text is None
    return diff.before_text is not None and diff.after_text is not None


def _resolve_texts(
    target: AmendmentTarget,
    before_map: ArticleMap,
    after_map: ArticleMap,
) -> tuple[str | None, str | None]:
    key = (target.article_no, target.article_sub_no)
    before = before_map.get(key)
    after = after_map.get(key)

    before_text = before.content if before else None
    after_text = after.content if after else None

    # 개정문이 항을 지목했으면 조 전체가 아니라 그 항만 보여준다(비교표가 읽히도록).
    if target.paragraph_no:
        before_text = (
            extract_paragraph(before.content, target.paragraph_no) if before else None
        ) or before_text
        after_text = (
            extract_paragraph(after.content, target.paragraph_no) if after else None
        ) or after_text

    if target.op is AmendOp.insert_article:
        before_text = None  # 신설이므로 개정 전은 존재하지 않는다
    elif target.op is AmendOp.delete_article:
        after_text = None

    return before_text, after_text


# --- 의안 ------------------------------------------------------------------

async def upsert_bill(session: AsyncSession, parsed: ParsedBill) -> bool:
    """의안 upsert. 상태가 바뀌면 bill_status_log 에 append 한다."""
    existing = await session.get(Bill, parsed.bill_id)
    status_changed = existing is None or existing.status != parsed.status

    stmt = (
        pg_insert(Bill)
        .values(
            bill_id=parsed.bill_id,
            bill_no=parsed.bill_no,
            name=parsed.name,
            assembly_term=parsed.assembly_term,
            propose_date=parsed.propose_date,
            committee=parsed.committee,
            committee_date=parsed.committee_date,
            proc_date=parsed.proc_date,
            status=parsed.status,
            raw_proc_result=parsed.raw_proc_result,
            bill_url=parsed.bill_url,
            proposal_reason=parsed.proposal_reason,
            raw_payload=parsed.raw,
        )
        .on_conflict_do_update(
            index_elements=[Bill.bill_id],
            set_={
                "name": parsed.name,
                "committee": parsed.committee,
                "committee_date": parsed.committee_date,
                "proc_date": parsed.proc_date,
                "status": parsed.status,
                "raw_proc_result": parsed.raw_proc_result,
                "bill_url": parsed.bill_url,
                "proposal_reason": parsed.proposal_reason,
                "raw_payload": parsed.raw,
            },
        )
    )
    await session.execute(stmt)

    if status_changed:
        session.add(
            BillStatusLog(
                bill_id=parsed.bill_id,
                status=parsed.status,
                raw_status=parsed.raw_proc_result,
                changed_at=parsed.proc_date,
            )
        )
    await session.flush()
    return status_changed


async def upsert_proposers(session: AsyncSession, rows: list[ParsedProposer]) -> int:
    """발의자.

    보정 ① 이후 키가 (bill_id, member_id) / (bill_id, member_name) 로 나뉘므로
    ON CONFLICT 대상을 고르기 까다롭다. 의안당 전량 교체가 더 단순하고 안전하다.
    """
    by_bill: dict[str, list[ParsedProposer]] = {}
    for row in rows:
        by_bill.setdefault(row.bill_id, []).append(row)

    total = 0
    for bill_id, group in by_bill.items():
        await session.execute(delete(BillProposer).where(BillProposer.bill_id == bill_id))
        for row in group:
            session.add(
                BillProposer(
                    bill_id=row.bill_id,
                    member_name=row.member_name,
                    member_id=row.member_id,
                    party=row.party,
                    is_primary=row.is_primary,
                )
            )
            total += 1
    await session.flush()
    return total


# --- 운영 ------------------------------------------------------------------

async def record_failure(
    session: AsyncSession,
    *,
    source: str,
    source_id: str | None,
    raw_payload: str,
    error: Exception,
) -> None:
    """파싱 실패 격리. 버리지 말고 모아뒀다가 재처리한다."""
    session.add(
        IngestFailure(
            source=source,
            source_id=source_id,
            raw_payload=raw_payload[:20000],
            error_type=type(error).__name__,
            error_message=str(error)[:2000],
        )
    )
    await session.flush()
