"""통과 법안 · 입법예고 · 본회의 표결 · 청원 조회.

표결은 국회 공개 기록을 그대로 보여 준다. 순위 · 점수 · 평가 문구를 만들지 않는다.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Bill, BillVote, Member, Petition
from app.models.enums import BillStatus
from app.parsers.assembly import REVOTE_FAILED
from app.queries import _attach_leads, _bill_select, _to_bill_item
from app.schemas.items import (
    BillItem,
    BillVoteOut,
    DateGroup,
    MemberVote,
    NoticesOut,
    PartyVote,
    PassedOut,
    PetitionList,
    PetitionOut,
    VoteTally,
)

PASSED = (BillStatus.passed, BillStatus.promulgated)
RESULT_KEYS = {1: "yes", 2: "no", 3: "abstain", 4: "absent"}


def vote_tally(vote: BillVote) -> VoteTally:
    absent = 0
    if vote.member_total is not None and vote.vote_total is not None:
        absent = max(vote.member_total - vote.vote_total, 0)
    return VoteTally(
        vote_date=vote.vote_date,
        member_total=vote.member_total,
        yes=vote.yes or 0,
        no=vote.no or 0,
        abstain=vote.abstain or 0,
        absent=absent,
    )


async def bill_vote(session: AsyncSession, bill_id: str) -> BillVoteOut | None:
    vote = await session.get(BillVote, bill_id)
    if vote is None:
        return None
    out = BillVoteOut(**vote_tally(vote).model_dump())
    if not vote.member_ids:
        return out

    rows = await session.execute(select(Member).where(Member.id.in_(vote.member_ids)))
    members = {m.id: m for m in rows.scalars()}
    parties: dict[str, PartyVote] = {}
    for member_id, code, party in zip(
        vote.member_ids, vote.results or [], vote.parties or [], strict=False
    ):
        member = members.get(member_id)
        if member is None:
            continue
        key = RESULT_KEYS.get(code, "unknown")
        out.members.append(
            MemberVote(
                name=member.name, party=party or None, district=member.district, result=key
            )
        )
        if key != "unknown":
            group = parties.setdefault(party or "무소속", PartyVote(party=party or "무소속"))
            setattr(group, key, getattr(group, key) + 1)
    # 의석 많은 정당부터 — 정렬 기준은 인원수뿐이다
    out.parties = sorted(
        parties.values(), key=lambda p: (-(p.yes + p.no + p.abstain + p.absent), p.party)
    )
    return out


async def _bills_by_day(
    session: AsyncSession, day, where: tuple, *, newest: bool, offset: int, limit: int | None
) -> tuple[int, list[DateGroup]]:
    """의안을 `day` 칸(처리일 · 의견 마감일)으로 묶는다 → (전체 건수, 날짜별 묶음)."""
    total = await session.scalar(select(func.count()).select_from(Bill).where(*where)) or 0
    stmt = (
        _bill_select()
        .where(*where)
        .order_by(day.desc() if newest else day.asc(), Bill.bill_no.desc(), Bill.bill_id)
        .offset(offset)
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    bills = (await session.execute(stmt)).all()
    items = [_to_bill_item(*row) for row in bills]
    await _attach_leads(session, items)
    await _attach_tallies(session, items)

    grouped: dict = {}  # 이미 날짜순으로 왔으므로 넣은 순서가 곧 묶음 순서다
    for row, item in zip(bills, items, strict=True):
        grouped.setdefault(getattr(row[0], day.key), []).append(item)
    counts = dict(
        (
            await session.execute(
                select(day, func.count()).where(*where, day.in_(list(grouped))).group_by(day)
            )
        ).tuples().all()
    ) if grouped else {}
    return total, [
        DateGroup(date=d, count=counts.get(d, len(rows)), items=rows) for d, rows in grouped.items()
    ]


async def passed_bills(
    session: AsyncSession, *, offset: int = 0, limit: int | None = None
) -> PassedOut:
    """본회의를 통과한 법안 — 처리일 최신순. 다시 표결해 부결된 법안은 뺀다."""
    where = (
        Bill.status.in_(PASSED),
        Bill.proc_date.is_not(None),
        Bill.revote_result.is_distinct_from(REVOTE_FAILED),
    )
    total, groups = await _bills_by_day(
        session, Bill.proc_date, where, newest=True, offset=offset, limit=limit
    )
    return PassedOut(total=total, groups=groups)


async def open_notices(
    session: AsyncSession, today: date, *, offset: int = 0, limit: int | None = None
) -> NoticesOut:
    """의견을 받는 중인 입법예고 — 마감이 가까운 순. 마감일 당일까지 포함한다."""
    total, groups = await _bills_by_day(
        session,
        Bill.notice_end_date,
        (Bill.notice_end_date >= today,),
        newest=False,
        offset=offset,
        limit=limit,
    )
    return NoticesOut(total=total, groups=groups)


async def _attach_tallies(session: AsyncSession, items: list[BillItem]) -> None:
    ids = [item.fact.bill_id for item in items]
    if not ids:
        return
    rows = await session.execute(select(BillVote).where(BillVote.bill_id.in_(ids)))
    tallies = {vote.bill_id: vote_tally(vote) for vote in rows.scalars()}
    for item in items:
        item.tally = tallies.get(item.fact.bill_id)


def _petition_out(p: Petition) -> PetitionOut:
    if p.pending:
        result, result_date = None, None
    elif p.plenary_result:
        result, result_date = p.plenary_result, p.plenary_date
    else:
        result, result_date = p.committee_result, p.committee_result_date
    return PetitionOut(
        petition_id=p.petition_id,
        petition_no=p.petition_no,
        name=p.name,
        kind=p.kind,
        petitioner=p.petitioner,
        introducer=p.introducer,
        agree_count=p.agree_count,
        received_date=p.received_date,
        pending=p.pending,
        committee=p.committee,
        committee_date=p.committee_date,
        result=result,
        result_date=result_date,
        source_url=p.link_url,
    )


async def petitions(
    session: AsyncSession, *, pending: bool, offset: int = 0, limit: int = 20
) -> PetitionList:
    """심사 중(접수 최신순) 또는 처리 완료(처리 최신순)."""
    counts = dict(
        (
            await session.execute(
                select(Petition.pending, func.count()).group_by(Petition.pending)
            )
        ).tuples().all()
    )
    if pending:
        order = (Petition.received_date.desc(), Petition.petition_no.desc())
    else:
        done_on = func.coalesce(
            Petition.plenary_date, Petition.committee_result_date, Petition.received_date
        )
        order = (done_on.desc(), Petition.petition_no.desc())
    rows = await session.execute(
        select(Petition)
        .where(Petition.pending.is_(pending))
        .order_by(*order)
        .offset(offset)
        .limit(limit)
    )
    return PetitionList(
        total=counts.get(pending, 0),
        pending=counts.get(True, 0),
        done=counts.get(False, 0),
        items=[_petition_out(p) for p in rows.scalars()],
    )
