"""조회 계층 — 라우터가 쓰는 재사용 쿼리.

AI 요약은 `ai_summaries` 에서 **LEFT JOIN** 으로 붙인다. 없으면 `ai=None` 이고,
프론트는 그때 정식명칭만 노출한다(제안이유 없는 법안이 여기 해당).
사용자 요청 경로에서 LLM 을 호출하는 일은 절대 없다.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy import (
    Select,
    Text,
    and_,
    bindparam,
    case,
    distinct,
    func,
    literal_column,
    or_,
    select,
    union,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.curation import DEPT_WINDOW_DAYS, diff_fragment, summarize_departments
from app.models import (
    AISummary,
    ArticleDiff,
    Bill,
    BillProposer,
    Law,
    LawHierarchy,
    LawVersion,
    ReactionCount,
)
from app.models.enums import BillStatus, DiffSource, ItemType
from app.parsers.amendment import is_boilerplate
from app.parsers.assembly import REVOTE_FAILED, bill_names_for_law, bill_target, enacted_name
from app.parsers.law_list import build_public_law_url
from app.schemas.items import (
    AIBrief,
    AIFields,
    BillDetail,
    BillFact,
    BillItem,
    BillLead,
    BillProgress,
    ChangeInfo,
    ChangePreview,
    DeptLaw,
    DeptSummary,
    DiffRow,
    LawDetail,
    LawFact,
    LawHistoryEntry,
    LawItem,
    ParentRef,
    ProposerOut,
    ReactionCounts,
    RelatedLaw,
    RelatedLaws,
    SearchOut,
    TargetLaw,
)


def _ai_brief(summary: AISummary | None) -> AIBrief | None:
    if summary is None:
        return None
    return AIBrief(
        easy_name=summary.easy_name,
        one_liner=summary.one_liner,
        impact=summary.impact,
        concerns=summary.concerns,
        model=summary.model,
        prompt_version=summary.prompt_version,
    )


def _ai_fields(summary: AISummary | None) -> AIFields | None:
    """상세 전용 — 해설 본문까지."""
    if summary is None:
        return None
    return AIFields(
        easy_name=summary.easy_name,
        one_liner=summary.one_liner,
        impact=summary.impact,
        summary=summary.summary,
        concerns=summary.concerns,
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
            source_url=build_public_law_url(
                law.name, version.promulgation_no, version.promulgation_date
            ),
        ),
        ai=_ai_brief(summary),
        reactions=_counts(counts),
    )


async def laws_effective_between(
    session: AsyncSession,
    start: date,
    end: date,
    dept_code: str | None = None,
) -> list[LawItem]:
    """기간 안의 시행 법령 **전부**.

    상한을 두지 않는다 — 하루에 수백 건이 몰리는 날이 있다(2026-10-02 은 379건).
    잘라내면 목록과 건수가 어긋난다. 기간은 라우터가 제한한다(MAX_RANGE_DAYS).
    """
    stmt = (
        _law_select()
        .where(LawVersion.effective_date.between(start, end))
        .order_by(LawVersion.effective_date, Law.name)
    )
    if dept_code:
        # 공동 소관은 "1290000,1451000" 처럼 이어져 온다 — 그중 하나만 맞아도 포함.
        stmt = stmt.where(func.concat(",", Law.dept_code, ",").contains(f",{dept_code},"))
    rows = (await session.execute(stmt)).all()
    items = [_to_law_item(*row) for row in rows]
    await _attach_parents(session, items)
    await _attach_changes(session, items, [row[0].id for row in rows])
    return items


PREVIEW_SCAN = 12  # 공포문은 보통 8~10줄


async def _attach_changes(
    session: AsyncSession, items: list[LawItem], version_ids: list[int]
) -> None:
    """피드 본문 — 버전별 비교표 행 수와 첫 행의 바뀐 구간 (쿼리 2회)."""
    if not version_ids:
        return
    counts = dict(
        (
            await session.execute(
                select(ArticleDiff.law_version_id, func.count())
                .where(ArticleDiff.law_version_id.in_(version_ids))
                .group_by(ArticleDiff.law_version_id)
            )
        ).all()
    )
    # 개정문 폴백은 앞쪽에 공포문(서명·날짜)이 끼어 있을 수 있어 앞 몇 줄 중 첫 '내용'을 고른다.
    heads = (
        await session.execute(
            select(ArticleDiff)
            .where(ArticleDiff.law_version_id.in_(version_ids))
            .where(ArticleDiff.ordering < PREVIEW_SCAN)
            .order_by(ArticleDiff.law_version_id, ArticleDiff.ordering)
        )
    ).scalars()
    first_by_version: dict[int, ArticleDiff] = {}
    boiler: dict[int, int] = {}
    for d in heads:
        if d.law_version_id in first_by_version:
            continue
        if d.source == DiffSource.raw and is_boilerplate(d.raw_clause or ""):
            boiler[d.law_version_id] = boiler.get(d.law_version_id, 0) + 1
            continue
        first_by_version[d.law_version_id] = d
    for item, version_id in zip(items, version_ids, strict=True):
        count = counts.get(version_id, 0) - boiler.get(version_id, 0)
        first = first_by_version.get(version_id)
        if count <= 0 or first is None:
            continue
        if first.source == DiffSource.raw:
            preview = ChangePreview(after=diff_fragment(None, first.raw_clause)[1])
        else:
            before, after = diff_fragment(first.before_text, first.after_text)
            preview = ChangePreview(before=before, after=after)
        item.change = ChangeInfo(count=count, source=first.source, preview=preview)


def _latest_effective():
    """법령별 최신 버전 시행일. 관련 법령에 '9월 15일 시행 예정' 을 붙일 때 쓴다."""
    return (
        select(LawVersion.law_id, func.max(LawVersion.effective_date).label("effective_date"))
        .group_by(LawVersion.law_id)
        .subquery()
    )


async def _attach_parents(session: AsyncSession, items: list[LawItem]) -> None:
    """하위법령 카드에 모법 한 줄을 붙인다 (쿼리 1회)."""
    ids = [item.fact.law_id for item in items]
    if not ids:
        return
    latest = _latest_effective()
    rows = await session.execute(
        select(LawHierarchy.child_law_id, Law.law_id, Law.name, latest.c.effective_date)
        .join(Law, Law.law_id == LawHierarchy.parent_law_id)
        .outerjoin(latest, latest.c.law_id == Law.law_id)
        .where(LawHierarchy.child_law_id.in_(ids))
        .order_by(Law.name)
    )
    parents: dict[str, ParentRef] = {}
    for child_id, parent_id, name, effective in rows:
        parents.setdefault(
            child_id, ParentRef(law_id=parent_id, name=name, effective_date=effective)
        )
    for item in items:
        item.parent = parents.get(item.fact.law_id)


async def law_detail(
    session: AsyncSession,
    law_id: str,
    *,
    on: date | None = None,
    diff_offset: int = 0,
    diff_limit: int | None = None,
) -> LawDetail | None:
    """법령 상세. 기본은 현행(체인의 마지막) 버전, `on` 을 주면 그날 시행 버전.

    공포 하나가 조항별로 여러 날 시행되면 버전이 날마다 따로라 비교표도 다르다
    (공소청사건사무규칙: 10-02 627행, 2027-02-05 3행). 날짜 화면에서 누른 카드는 그날 버전을
    보여야 한다. 그 날짜 버전이 없으면 현행으로.

    비교표는 `diff_offset`/`diff_limit` 로 자른다 — 통째로 실으면 화면이 MB 단위가 된다.
    `diff_count` 는 전체.
    """
    row = None
    if on is not None:
        stmt = _law_select().where(Law.law_id == law_id, LawVersion.effective_date == on)
        row = (await session.execute(stmt.limit(1))).first()
    if row is None:
        stmt = _law_select().where(Law.law_id == law_id, LawVersion.is_current.is_(True))
        row = (await session.execute(stmt.limit(1))).first()
    if row is None:
        return None
    version, law, summary, counts = row
    base = _to_law_item(version, law, summary, counts)

    diff_count, diff_rows = await _diff_rows(session, version.id, diff_offset, diff_limit)
    diff: list[DiffRow] = []
    raw_clauses: list[str] = []
    diff_source: DiffSource | None = None
    for d in diff_rows:
        diff_source = d.source  # 한 버전의 비교표는 출처가 하나다(버전 단위 전량 교체)
        if d.source is DiffSource.raw:
            # 신구법 데이터가 없다 → 비교표 대신 개정문 원문(폴백은 정상 경로).
            if d.raw_clause and not is_boilerplate(d.raw_clause):
                raw_clauses.append(d.raw_clause)
            continue
        diff.append(
            DiffRow(
                article_label=d.article_no,
                article_title=d.article_title,
                before=d.before_text,
                after=d.after_text,
                change_type=d.change_type,
            )
        )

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

    bills, bill_count = await _bills_for_law(session, law)
    return LawDetail(
        **base.model_dump(exclude={"ai"}),
        ai=_ai_fields(summary),
        diff=diff,
        diff_count=diff_count,
        diff_source=diff_source,
        raw_clauses=raw_clauses,
        history=history,
        related=await _related_laws(session, law_id),
        bills=bills,
        bill_count=bill_count,
    )


LAW_BILLS_LIMIT = 5


async def _diff_rows(
    session: AsyncSession, version_id: int, offset: int, limit: int | None
) -> tuple[int, list[ArticleDiff]]:
    """(비교표 전체 행 수, 이번 쪽의 비교표 행 + 개정문 원문) — 조회 한 번.

    비교표(api)만 자른다. 개정문 원문(raw)은 몇 줄이라 그대로 둔다.
    """
    is_raw = ArticleDiff.source == DiffSource.raw
    numbered = (
        select(
            ArticleDiff.id,
            is_raw.label("is_raw"),
            func.row_number()
            .over(partition_by=is_raw, order_by=(ArticleDiff.ordering, ArticleDiff.id))
            .label("pos"),
            func.count().filter(~is_raw).over().label("total"),
        )
        .where(ArticleDiff.law_version_id == version_id)
        .subquery()
    )
    page = numbered.c.pos > offset
    if limit is not None:
        page &= numbered.c.pos <= offset + limit
    rows = (
        await session.execute(
            select(ArticleDiff, numbered.c.total)
            .join(numbered, numbered.c.id == ArticleDiff.id)
            # 첫 비교표 행은 늘 가져온다 — 범위를 넘긴 쪽이어도 전체 수를 알 수 있게
            .where(numbered.c.is_raw | page | (numbered.c.pos == 1))
            .order_by(numbered.c.is_raw, numbered.c.pos)
        )
    ).all()
    if not rows:
        return 0, []
    diffs = [diff for diff, _ in rows]
    if offset and diffs[0].source is not DiffSource.raw:
        diffs = diffs[1:]  # 전체 수를 알려고 덤으로 가져온 첫 행
    return rows[0][1], diffs


async def _bills_for_law(session: AsyncSession, law: Law) -> tuple[list[BillItem], int]:
    """이 법을 고치려는 발의 법안 — 의안명 정확 일치. 의안은 법률만 고친다."""
    if law.law_type != "법률":
        return [], 0
    names = bill_names_for_law(law.name)
    total = select(func.count()).select_from(Bill).where(Bill.name.in_(names)).scalar_subquery()
    rows = (
        await session.execute(
            _bill_select()
            .add_columns(total)
            .where(Bill.name.in_(names))
            .order_by(Bill.propose_date.desc(), Bill.bill_id.desc())
            .limit(LAW_BILLS_LIMIT)
        )
    ).all()
    if not rows:
        return [], 0
    items = [_to_bill_item(bill, summary, counts) for bill, summary, counts, _ in rows]
    await _attach_leads(session, items)
    return items, rows[0][3]


async def _related_laws(session: AsyncSession, law_id: str) -> RelatedLaws:
    """양방향 관련 법령. 각 법령의 최신 버전 시행일을 함께 준다(\"9월 15일 시행 예정\")."""
    latest = _latest_effective()
    rows = await session.execute(
        select(Law, LawHierarchy.relation, latest.c.effective_date, LawHierarchy.child_law_id)
        .join(
            LawHierarchy,
            or_(
                and_(LawHierarchy.child_law_id == law_id, LawHierarchy.parent_law_id == Law.law_id),
                and_(LawHierarchy.parent_law_id == law_id, LawHierarchy.child_law_id == Law.law_id),
            ),
        )
        .outerjoin(latest, latest.c.law_id == Law.law_id)
        .order_by(latest.c.effective_date, Law.name)
    )
    related = RelatedLaws(parents=[], children=[])
    for law, relation, effective, child_id in rows:
        entry = RelatedLaw(
            law_id=law.law_id,
            name=law.name,
            law_type=law.law_type,
            relation=relation,
            effective_date=effective,
        )
        (related.parents if child_id == law_id else related.children).append(entry)
    return related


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


async def department_summaries(session: AsyncSession, today: date) -> list[DeptSummary]:
    """부처 목록 — 기준일 ±DEPT_WINDOW_DAYS 안의 시행 항목으로 집계.

    반년치 시행 항목을 다 훑으므로 필요한 컬럼만 읽는다 (LawItem 을 만들면 수천 건이라 느리다).
    """
    window = timedelta(days=DEPT_WINDOW_DAYS)
    stmt = (
        select(
            Law.dept_code, Law.law_id, Law.name, AISummary.easy_name, LawVersion.effective_date
        )
        .join(Law, Law.law_id == LawVersion.law_id)
        .outerjoin(AISummary, _summary_join(ItemType.law, Law.law_id))
        .where(LawVersion.effective_date.between(today - window, today + window))
        .where(Law.dept_code.is_not(None))
    )
    names = await dept_names(session)
    rows = []
    for dept_code, law_id, official_name, easy_name, effective in await session.execute(stmt):
        entry = DeptLaw(law_id=law_id, title=easy_name or official_name, effective_date=effective)
        for code in _split(dept_code):
            if code in names:
                rows.append((code, names[code], entry))
    return summarize_departments(rows, today)


async def active_dept_codes(session: AsyncSession, today: date) -> set[str]:
    """화면(/dept/{code})이 있는 부처 — department_summaries 와 같은 기준, 코드만 가볍게."""
    window = timedelta(days=DEPT_WINDOW_DAYS)
    rows = await session.execute(
        select(Law.dept_code)
        .join(LawVersion, LawVersion.law_id == Law.law_id)
        .where(LawVersion.effective_date.between(today - window, today + window))
        .where(Law.dept_code.is_not(None))
        .distinct()
    )
    codes = {code for (joined,) in rows for code in _split(joined)}
    return codes & set(await dept_names(session))


def _split(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


async def dept_names(session: AsyncSession) -> dict[str, str]:
    """소관부처코드 → 부처명.

    공동 소관은 코드와 이름이 **각자 정렬돼** 온다("1160100,1320000" / "경찰청,금융위원회").
    자리로 짝지으면 엉뚱하게 붙으므로, 단독 소관 행에서 짝을 배우고
    공동 소관 행은 하나만 남았을 때 소거법으로 채운다. 끝내 모르는 코드는 버린다.
    """
    pairs = (await session.execute(select(Law.dept_code, Law.dept_name).distinct())).all()
    names: dict[str, str] = {}
    joint: list[tuple[list[str], list[str]]] = []
    for code_raw, name_raw in pairs:
        codes, labels = _split(code_raw), _split(name_raw)
        if len(codes) == 1 and len(labels) == 1:
            names.setdefault(codes[0], labels[0])
        elif codes and len(codes) == len(labels):
            joint.append((codes, labels))
    changed = True
    while changed:
        changed = False
        for codes, labels in joint:
            unknown = [c for c in codes if c not in names]
            left = [n for n in labels if n not in {names.get(c) for c in codes}]
            if len(unknown) == 1 and len(left) == 1:
                names[unknown[0]] = left[0]
                changed = True
    return names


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


def _bill_status(bill: Bill) -> BillStatus:
    """목록 API 는 첫 표결 결과만 준다 — 다시 표결해 부결된 법안을 '통과'로 보여 주지 않는다."""
    return BillStatus.rejected if bill.revote_result == REVOTE_FAILED else bill.status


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
            notice_end_date=bill.notice_end_date,
            status=_bill_status(bill),
            raw_proc_result=bill.raw_proc_result,
            source_url=bill.bill_url,
            proposer=bill.proposer,
            proposer_kind=bill.proposer_kind,
        ),
        ai=_ai_brief(summary),
        reactions=_counts(counts),
        reason_preview=_reason_preview(bill.proposal_reason),
    )


def _reason_preview(text: str | None) -> str | None:
    if not text:
        return None
    flat = _REASON_HEAD.sub("", " ".join(text.split()))
    return flat if len(flat) <= REASON_PREVIEW else flat[:REASON_PREVIEW].rstrip() + "…"


async def bills_proposed_between(
    session: AsyncSession,
    start: date,
    end: date,
    *,
    offset: int = 0,
    limit: int | None = None,
) -> list[BillItem]:
    """기간 안의 발의 법안 (최신순). 기본은 전부 — 화면은 `offset`/`limit` 으로 나눠 받는다
    (한 달 700건이면 카드만 수 MB)."""
    stmt = (
        _bill_select()
        .where(Bill.propose_date.between(start, end))
        .order_by(Bill.propose_date.desc(), Bill.bill_no.desc(), Bill.bill_id)
        .offset(offset)
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    rows = await session.execute(stmt)
    items = [_to_bill_item(*row) for row in rows]
    await _attach_leads(session, items)
    return items


REASON_PREVIEW = 160
# 본문 앞의 "제안이유 및 주요내용" / "제안이유" 제목은 미리보기에서 뗀다
_REASON_HEAD = re.compile(r"^\s*제안\s*이유(\s*및\s*주요\s*내용)?\s*")


async def _attach_leads(session: AsyncSession, items: list[BillItem]) -> None:
    """피드 머리 — 대표발의자·정당·발의자 수 (쿼리 1회)."""
    ids = [item.fact.bill_id for item in items]
    if not ids:
        return
    rows = await session.execute(
        select(BillProposer).where(BillProposer.bill_id.in_(ids)).order_by(BillProposer.id)
    )
    groups: dict[str, list[BillProposer]] = {}
    for proposer in rows.scalars():
        groups.setdefault(proposer.bill_id, []).append(proposer)
    for item in items:
        group = groups.get(item.fact.bill_id)
        if not group:
            continue
        lead = next((p for p in group if p.is_primary), group[0])
        item.lead = BillLead(name=lead.member_name, party=lead.party, count=len(group))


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
    return BillDetail(
        **base.model_dump(exclude={"ai"}),
        ai=_ai_fields(summary),
        target=await _bill_target(session, bill.name),
        proposers=proposers,
        proposal_reason=bill.proposal_reason,
        progress=await _bill_progress(session, bill),
        vote=await _bill_vote(session, bill_id),
    )


_NAME_NOISE = re.compile(r"[\s·ㆍ・‧]")  # 가운뎃점은 국회 '·' · 법제처 'ㆍ' 로 다르게 온다


async def _bill_progress(session: AsyncSession, bill: Bill) -> BillProgress:
    out = BillProgress.model_validate(bill)
    if not (bill.promulgation_date and bill.promulgation_no):
        return out
    out.law_url = build_public_law_url(
        _enacted(bill), bill.promulgation_no, bill.promulgation_date
    )
    law = (await enacted_laws(session, [bill])).get(bill.bill_id)
    if law:
        out.law_id, out.effective_date = law
    return out


def _enacted(bill: Bill) -> str:
    return bill.promulgated_law or enacted_name(bill.name)


async def enacted_laws(session: AsyncSession, bills: list[Bill]) -> dict[str, tuple[str, date]]:
    """공포된 법안 → (우리가 가진 그 법령의 law_id, 시행일). 없는 법이면 빠진다.

    공포번호 하나에 여러 법령이 딸려 온다(부칙의 타법개정) — 이름까지 같아야 이 법안의 법이다.
    조문마다 시행일이 다르면 같은 공포로 버전이 여럿이다. 가장 이른 시행일을 쓴다.
    """
    numbers = {b.promulgation_no for b in bills if b.promulgation_no and b.promulgation_date}
    if not numbers:
        return {}
    rows = await session.execute(
        select(
            LawVersion.promulgation_no,
            LawVersion.promulgation_date,
            Law.name,
            Law.law_id,
            LawVersion.effective_date,
        )
        .join(Law, Law.law_id == LawVersion.law_id)
        .where(LawVersion.promulgation_no.in_(numbers))
        .order_by(LawVersion.effective_date)
    )
    found: dict[tuple, tuple[str, date]] = {}
    for number, promulgated, name, law_id, effective_date in rows:
        key = (number, promulgated, _NAME_NOISE.sub("", name))
        found.setdefault(key, (law_id, effective_date))
    out = {}
    for b in bills:
        law = found.get(
            (b.promulgation_no, b.promulgation_date, _NAME_NOISE.sub("", _enacted(b)))
        )
        if law:
            out[b.bill_id] = law
    return out


async def _bill_vote(session: AsyncSession, bill_id: str):
    from app.assembly_queries import bill_vote  # 순환 import 회피 (그쪽이 이 모듈을 쓴다)

    return await bill_vote(session, bill_id)


async def _bill_target(session: AsyncSession, bill_name: str) -> TargetLaw | None:
    parsed = bill_target(bill_name)
    if parsed is None:
        return None
    name, kind = parsed
    law_id = (
        await session.execute(select(Law.law_id).where(Law.name == name).limit(1))
    ).scalar_one_or_none()
    return TargetLaw(name=name, kind=kind, law_id=law_id)


async def latest_bill_date(session: AsyncSession, today: date) -> date | None:
    """오늘 이전(포함) 가장 최근 발의일."""
    return (
        await session.execute(select(func.max(Bill.propose_date)).where(Bill.propose_date <= today))
    ).scalar_one_or_none()


async def bill_calendar(session: AsyncSession, start: date, end: date) -> list[tuple[date, int]]:
    rows = await session.execute(
        select(Bill.propose_date, func.count())
        .where(Bill.propose_date.between(start, end))
        .group_by(Bill.propose_date)
        .order_by(Bill.propose_date)
    )
    return [(d, c) for d, c in rows]


# --- 검색 ------------------------------------------------------------------
# 띄어쓰기는 양쪽에서 지운다 — "자동차 관리법" 으로 쳐도 "자동차관리법" 이 나온다.
# 부분 일치는 띄어쓰기를 지운 식에 건 GIN trigram 인덱스(models.base.squash_trgm_index)로 찾는다.
# 그 인덱스를 타려면 쿼리의 식이 인덱스 식과 글자 그대로 같아야 해서 ' ' · '' 를 바인드
# 파라미터가 아닌 SQL 리터럴로 넣는다.


def _squash(col):
    return func.replace(col, literal_column("' '"), literal_column("''"))


def _escape_like(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _contains(q: str, col):
    # 패턴은 SQL 에 값으로 박아(literal_execute) 검색어마다 계획을 새로 세우게 한다.
    # 바인드 파라미터면 Postgres 가 몇 번 뒤 검색어와 무관한 공용 계획으로 바꿔, 걸리는 건수가
    # 많은 검색어에도 trigram 인덱스를 골라 오히려 느려진다(실측 0.3초 → 0.6초).
    pattern = bindparam(None, f"%{_escape_like(q)}%", type_=Text, literal_execute=True)
    return _squash(col).ilike(pattern, escape="\\")


def _rank(q: str, *cols):
    """순위: 0 정확히 일치 · 1 앞부분 일치 · 2 포함 · 3 이름에는 없고 AI 키워드에만 걸림."""
    term = _escape_like(q)
    return case(
        (or_(*(_squash(c) == q for c in cols)), 0),
        (or_(*(_squash(c).ilike(f"{term}%", escape="\\") for c in cols)), 1),
        (or_(*(_squash(c).ilike(f"%{term}%", escape="\\") for c in cols)), 2),
        else_=3,
    )


TRGM_MIN_LEN = 3  # trigram 인덱스는 세 글자 이상 검색어에만 쓸 수 있다


def _match(q: str, id_col, cols, item_type: ItemType):
    """이름 · AI 쉬운 이름 · AI 키워드에 q 가 들어간 항목. AISummary 가 JOIN 된 쿼리에 건다.

    키워드(`ai_summaries.keywords`, 쉼표로 이음)는 이름에 그 말이 없는 법도 내용으로 찾게 해 준다
    — '전세사기' 로 「주택임대차보호법」. 순위는 `_rank` 가 이름에 걸린 것 뒤로 보낸다.

    세 글자 이상이면 테이블마다 trigram 인덱스로 id 를 찾아 UNION 한다 — 두 테이블에 걸친 OR 를
    JOIN 뒤에 걸면 인덱스를 못 타고 전체를 읽는다 (5만 건에서 0.35초 → 0.08초).
    더 짧으면 인덱스를 못 쓰고 대부분이 걸리므로, 어차피 전체를 읽는 JOIN 뒤 OR 가 UNION 보다 빠르다
    ('법' 의안 목록 0.25초 → 0.05초).
    """
    summary_cols = (AISummary.easy_name, AISummary.keywords)
    if len(q) < TRGM_MIN_LEN:
        return or_(*(_contains(q, c) for c in (*cols, *summary_cols)))
    own = select(id_col).where(or_(*(_contains(q, c) for c in cols)))
    ai = select(AISummary.target_id).where(
        AISummary.target_type == item_type, or_(*(_contains(q, c) for c in summary_cols))
    )
    return id_col.in_(select(union(own, ai).subquery().c[0]))


def _summary_join(item_type: ItemType, id_col):
    return (AISummary.target_type == item_type) & (AISummary.target_id == id_col)


async def search(
    session: AsyncSession, q: str, limit: int, today: date, offset: int = 0
) -> SearchOut:
    """`offset` 은 법령 · 법안 목록에 똑같이 건다 (종류별 탭의 쪽 나눔)."""
    q = "".join(q.split())
    law_cond = _match(q, Law.law_id, (Law.name, Law.short_name), ItemType.law)
    bill_cond = _match(q, Bill.bill_id, (Bill.name,), ItemType.bill)
    law_rank = _rank(q, Law.name, Law.short_name, AISummary.easy_name)
    bill_rank = _rank(q, Bill.name, AISummary.easy_name)

    # 법령당 버전 하나 — 다가올 시행일 중 가장 가까운 것, 없으면 가장 최근 것
    upcoming = LawVersion.effective_date >= today
    picked = (
        select(LawVersion.id)
        .distinct(LawVersion.law_id)
        .join(Law, Law.law_id == LawVersion.law_id)
        .outerjoin(AISummary, _summary_join(ItemType.law, Law.law_id))
        .where(law_cond)
        .order_by(
            LawVersion.law_id,
            case((upcoming, 0), else_=1),
            case((upcoming, LawVersion.effective_date)),
            LawVersion.effective_date.desc(),
        )
    )
    law_rows = (
        await session.execute(
            _law_select()
            .where(LawVersion.id.in_(picked))
            # 같은 순위면 짧은 이름 먼저 — '자동차' 에 법률이 시행령보다 앞선다
            .order_by(
                law_rank,
                func.length(Law.name),
                LawVersion.effective_date.desc(),
                Law.name,
                Law.law_id,  # 쪽을 나눠도 순서가 흔들리지 않게
            )
            .offset(offset)
            .limit(limit)
        )
    ).all()
    laws = [_to_law_item(*row) for row in law_rows]
    await _attach_parents(session, laws)
    await _attach_changes(session, laws, [row[0].id for row in law_rows])

    bill_rows = await session.execute(
        _bill_select()
        .where(bill_cond)
        .order_by(bill_rank, Bill.propose_date.desc(), Bill.bill_no.desc(), Bill.bill_id)
        .offset(offset)
        .limit(limit)
    )
    bills = [_to_bill_item(*row) for row in bill_rows]
    await _attach_leads(session, bills)

    law_total = await session.scalar(
        select(func.count(distinct(Law.law_id)))
        .select_from(Law)
        .outerjoin(AISummary, _summary_join(ItemType.law, Law.law_id))
        .where(law_cond)
    )
    bill_total = await session.scalar(
        select(func.count(distinct(Bill.bill_id)))
        .select_from(Bill)
        .outerjoin(AISummary, _summary_join(ItemType.bill, Bill.bill_id))
        .where(bill_cond)
    )
    return SearchOut(
        q=q, law_total=law_total or 0, bill_total=bill_total or 0, laws=laws, bills=bills
    )
