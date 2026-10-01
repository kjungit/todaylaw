"""조회 계층 — 라우터가 쓰는 재사용 쿼리.

AI 요약은 `ai_summaries` 에서 **LEFT JOIN** 으로 붙인다. 없으면 `ai=None` 이고,
프론트는 그때 정식명칭만 노출한다(제안이유 없는 법안이 여기 해당).
사용자 요청 경로에서 LLM 을 호출하는 일은 절대 없다.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AISummary,
    ArticleDiff,
    Bill,
    BillProposer,
    BillStatusLog,
    Law,
    LawVersion,
    ReactionCount,
)
from app.models.enums import ItemType
from app.models.law import DIFF_MIN_CONFIDENCE
from app.schemas.items import (
    AIFields,
    BillDetail,
    BillFact,
    BillItem,
    BillTimelineEntry,
    DiffRow,
    LawDetail,
    LawFact,
    LawHistoryEntry,
    LawItem,
    ProposerOut,
    ReactionCounts,
)


def _ai_fields(summary: AISummary | None) -> AIFields | None:
    if summary is None:
        return None
    return AIFields(
        easy_name=summary.easy_name,
        one_liner=summary.one_liner,
        summary=summary.summary,
        model=summary.model,
        prompt_version=summary.prompt_version,
    )


def _counts(row: ReactionCount | None) -> ReactionCounts:
    if row is None:
        return ReactionCounts()
    return ReactionCounts(likes=row.likes, dislikes=row.dislikes)


def _law_select() -> Select:
    return (
        select(LawVersion, Law, AISummary, ReactionCount)
        .join(Law, Law.law_id == LawVersion.law_id)
        .outerjoin(
            AISummary,
            (AISummary.target_type == ItemType.law) & (AISummary.target_id == Law.law_id),
        )
        .outerjoin(
            ReactionCount,
            (ReactionCount.target_type == ItemType.law)
            & (ReactionCount.target_id == Law.law_id),
        )
    )


def _to_law_item(version: LawVersion, law: Law, summary, counts) -> LawItem:
    return LawItem(
        fact=LawFact(
            law_id=law.law_id,
            official_name=law.name,
            short_name=law.short_name,
            law_type=law.law_type,
            dept_name=law.dept_name,
            dept_code=law.dept_code,
            revision_type=version.revision_type.value if version.revision_type else None,
            effective_date=version.effective_date,
            promulgation_date=version.promulgation_date,
            expiry_date=version.expiry_date,
            is_current=version.is_current,
            source_url=law.detail_url,
        ),
        ai=_ai_fields(summary),
        reactions=_counts(counts),
    )


async def laws_effective_between(
    session: AsyncSession,
    start: date,
    end: date,
    dept_code: str | None = None,
    limit: int = 200,
) -> list[LawItem]:
    stmt = (
        _law_select()
        .where(LawVersion.effective_date.between(start, end))
        .order_by(LawVersion.effective_date, Law.name)
        .limit(limit)
    )
    if dept_code:
        stmt = stmt.where(Law.dept_code == dept_code)
    rows = await session.execute(stmt)
    return [_to_law_item(*row) for row in rows]


async def law_detail(session: AsyncSession, law_id: str) -> LawDetail | None:
    stmt = (
        _law_select()
        .where(Law.law_id == law_id, LawVersion.is_current.is_(True))
        .limit(1)
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        return None
    version, law, summary, counts = row
    base = _to_law_item(version, law, summary, counts)

    diff_rows = await session.execute(
        select(ArticleDiff)
        .where(ArticleDiff.law_version_id == version.id)
        .order_by(ArticleDiff.ordering)
    )
    diff: list[DiffRow] = []
    raw_clauses: list[str] = []
    for d in diff_rows.scalars():
        if d.parse_confidence >= DIFF_MIN_CONFIDENCE:
            diff.append(
                DiffRow(
                    article_label=d.article_no,
                    article_title=d.article_title,
                    before=d.before_text,
                    after=d.after_text,
                    change_type=d.change_type,
                )
            )
        elif d.raw_clause:
            # 저신뢰 행은 비교표에서 빼고 개정문 원문으로 대신 보여준다(폴백은 정상 경로).
            raw_clauses.append(d.raw_clause)

    history_rows = await session.execute(
        select(LawVersion)
        .where(LawVersion.law_id == law_id)
        .order_by(LawVersion.effective_date.desc())
    )
    history = [
        LawHistoryEntry(
            effective_date=v.effective_date,
            revision_type=v.revision_type.value if v.revision_type else None,
            is_current=v.is_current,
        )
        for v in history_rows.scalars()
    ]

    return LawDetail(**base.model_dump(), diff=diff, raw_clauses=raw_clauses, history=history)


async def law_calendar(session: AsyncSession, start: date, end: date) -> list[tuple[date, int]]:
    rows = await session.execute(
        select(LawVersion.effective_date, func.count())
        .where(LawVersion.effective_date.between(start, end))
        .group_by(LawVersion.effective_date)
        .order_by(LawVersion.effective_date)
    )
    return [(d, c) for d, c in rows]


async def law_departments(session: AsyncSession) -> list[tuple[str | None, str | None, int]]:
    rows = await session.execute(
        select(Law.dept_code, Law.dept_name, func.count())
        .group_by(Law.dept_code, Law.dept_name)
        .order_by(func.count().desc(), Law.dept_name)
    )
    return [(code, name, count) for code, name, count in rows]


# --- 의안 ------------------------------------------------------------------

def _bill_select() -> Select:
    return (
        select(Bill, AISummary, ReactionCount)
        .outerjoin(
            AISummary,
            (AISummary.target_type == ItemType.bill) & (AISummary.target_id == Bill.bill_id),
        )
        .outerjoin(
            ReactionCount,
            (ReactionCount.target_type == ItemType.bill)
            & (ReactionCount.target_id == Bill.bill_id),
        )
    )


def _to_bill_item(bill: Bill, summary, counts) -> BillItem:
    return BillItem(
        fact=BillFact(
            bill_id=bill.bill_id,
            bill_no=bill.bill_no,
            official_name=bill.name,
            assembly_term=bill.assembly_term,
            propose_date=bill.propose_date,
            committee=bill.committee,
            proc_date=bill.proc_date,
            status=bill.status,
            raw_proc_result=bill.raw_proc_result,
            source_url=bill.bill_url,
        ),
        ai=_ai_fields(summary),
        reactions=_counts(counts),
    )


async def bills_proposed_between(
    session: AsyncSession, start: date, end: date, limit: int = 200
) -> list[BillItem]:
    rows = await session.execute(
        _bill_select()
        .where(Bill.propose_date.between(start, end))
        .order_by(Bill.propose_date.desc(), Bill.bill_no.desc())
        .limit(limit)
    )
    return [_to_bill_item(*row) for row in rows]


async def bill_detail(session: AsyncSession, bill_id: str) -> BillDetail | None:
    row = (await session.execute(_bill_select().where(Bill.bill_id == bill_id))).first()
    if row is None:
        return None
    bill, summary, counts = row
    base = _to_bill_item(bill, summary, counts)

    proposer_rows = await session.execute(
        select(BillProposer)
        .where(BillProposer.bill_id == bill_id)
        .order_by(BillProposer.is_primary.desc(), BillProposer.member_name)
    )
    proposers = [
        ProposerOut(member_name=p.member_name, party=p.party, is_primary=p.is_primary)
        for p in proposer_rows.scalars()
    ]
    log_rows = await session.execute(
        select(BillStatusLog)
        .where(BillStatusLog.bill_id == bill_id)
        .order_by(BillStatusLog.detected_at, BillStatusLog.id)
    )
    timeline = [
        BillTimelineEntry(status=e.status, raw_status=e.raw_status, changed_at=e.changed_at)
        for e in log_rows.scalars()
    ]
    return BillDetail(
        **base.model_dump(),
        proposers=proposers,
        proposal_reason=bill.proposal_reason,
        timeline=timeline,
    )


async def bill_calendar(session: AsyncSession, start: date, end: date) -> list[tuple[date, int]]:
    rows = await session.execute(
        select(Bill.propose_date, func.count())
        .where(Bill.propose_date.between(start, end))
        .group_by(Bill.propose_date)
        .order_by(Bill.propose_date)
    )
    return [(d, c) for d, c in rows]
