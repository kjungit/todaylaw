"""적재 로직.

절대 규칙 3가지 (`.docs/00_최종정리.md` 6절):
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
    BillVote,
    IngestFailure,
    Law,
    LawHierarchy,
    LawVersion,
    Member,
    Petition,
)
from app.models.enums import ChangeType, DiffSource, LawRelation
from app.parsers.amendment import AmendOp, format_article_label, parse_amendment
from app.parsers.assembly import (
    ParsedBill,
    ParsedMemberVote,
    ParsedPendingPetition,
    ParsedPetition,
    ParsedPetitionDetail,
    ParsedProposer,
    ParsedVoteTotal,
)
from app.parsers.law_list import ParsedLawRow
from app.parsers.old_and_new import OldAndNewArticle
from app.redact import redact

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
            raw_extra=row.raw_extra,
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


async def replace_diffs_from_api(
    session: AsyncSession,
    version: LawVersion,
    parts: list[tuple[str, list[OldAndNewArticle]]],
) -> list[ArticleDiff]:
    """신구법 API 결과로 비교표를 교체한다 (source='api').

    개정 전/후 조문을 법제처가 직접 주므로 그대로 옮긴다 — 이 서비스의 시그니처.
    `parts` 는 (신구법일련번호, 행들) — 같은 날 시행되는 공포가 여럿이면 여러 개다.
    버전 단위 전량 교체라 재실행해도 결과가 같다(멱등).
    """
    await session.execute(delete(ArticleDiff).where(ArticleDiff.law_version_id == version.id))
    diffs: list[ArticleDiff] = []
    labels: set[str] = set()
    for seq, articles in parts:
        for article in articles:
            # 공포가 여럿이면 같은 조항이 두 공포에 다 나올 수 있다 — (버전, 조항) 은 유일해야 한다
            label, n = article.label, 1
            while label in labels:
                n += 1
                label = f"{article.label} ({n})"
            labels.add(label)
            diffs.append(
                ArticleDiff(
                    law_version_id=version.id,
                    article_no=label,
                    article_title=article.title,
                    before_text=article.before,
                    after_text=article.after,
                    change_type=article.change_type,
                    old_and_new_seq=seq,
                    source=DiffSource.api,
                    ordering=len(diffs),
                )
            )
    session.add_all(diffs)
    await session.flush()
    return diffs


async def replace_diffs_from_raw(
    session: AsyncSession, version: LawVersion, amendment_lines: list[str]
) -> list[ArticleDiff]:
    """신구법 데이터가 없을 때의 폴백 (source='raw').

    개정문 원문을 그대로 남겨 화면에 노출한다. 개정문 파서는 **위치 라벨과 신설/삭제 구분**
    에만 쓰고, 전/후 본문은 채우지 않는다(이전 버전 본문을 조회하지 않기로 했으므로).
    """
    await session.execute(delete(ArticleDiff).where(ArticleDiff.law_version_id == version.id))

    diffs: list[ArticleDiff] = []
    seen: set[str] = set()
    for ordering, target in enumerate(parse_amendment(amendment_lines)):
        label = (
            format_article_label(target.article_no, target.article_sub_no, target.paragraph_no)
            if target.matched and target.article_no
            else f"개정문 {ordering + 1}"
        )
        if label in seen:
            label = f"개정문 {ordering + 1}"
        seen.add(label)
        diffs.append(
            ArticleDiff(
                law_version_id=version.id,
                article_no=label,
                change_type=_change_type(target.op),
                raw_clause=target.clause,
                source=DiffSource.raw,
                ordering=ordering,
            )
        )
    session.add_all(diffs)
    await session.flush()
    return diffs


def _change_type(op: AmendOp) -> ChangeType:
    if op is AmendOp.insert_article:
        return ChangeType.insert
    if op is AmendOp.delete_article:
        return ChangeType.delete
    return ChangeType.amend


# 하위법령 접미사 → 관계. "자동차관리법 시행령" 의 모법은 "자동차관리법".
_CHILD_SUFFIXES = (
    (" 시행령", LawRelation.enforcement_decree),
    (" 시행규칙", LawRelation.enforcement_rule),
)


def parent_name_of(name: str) -> tuple[str, LawRelation] | None:
    """하위법령 이름 → (모법 이름, 관계). 하위법령 이름이 아니면 None.

    수집(link_hierarchy)과 검증 도구(app.tools.hierarchy)가 같은 규칙을 쓴다.
    """
    for suffix, relation in _CHILD_SUFFIXES:
        if name.endswith(suffix):
            return name.removesuffix(suffix).strip(), relation
    return None


async def link_hierarchy(session: AsyncSession) -> int:
    """모법-하위법령 매칭 → law_hierarchy. 새로 연결한 건수를 돌려준다.

    법령명 접두사가 laws.name 과 **정확히** 일치할 때만 잇는다. '자동차손해배상 보장법'
    처럼 비슷한 이름이 섞이므로 부분일치는 쓰지 않는다. 멱등(ON CONFLICT DO NOTHING).
    """
    rows = await session.execute(select(Law.law_id, Law.name))
    by_name = {name: law_id for law_id, name in rows}

    linked = 0
    for name, child_id in by_name.items():
        found = parent_name_of(name)
        if found is None:
            continue
        parent_name, relation = found
        parent_id = by_name.get(parent_name)
        if parent_id is None or parent_id == child_id:
            continue
        result = await session.execute(
            pg_insert(LawHierarchy)
            .values(parent_law_id=parent_id, child_law_id=child_id, relation=relation)
            .on_conflict_do_nothing(constraint="uq_hierarchy")
        )
        linked += result.rowcount or 0
    await session.flush()
    return linked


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
            proposer=parsed.proposer,
            proposer_kind=parsed.proposer_kind,
            raw_extra=parsed.raw_extra,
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
                "proposer": parsed.proposer,
                "proposer_kind": parsed.proposer_kind,
                "raw_extra": parsed.raw_extra,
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


async def set_proposal_reason(session: AsyncSession, bill_id: str, text: str | None) -> None:
    """제안이유는 목록과 다른 API 에서 온다. 목록 upsert 가 이 값을 지우지 않도록 따로 쓴다."""
    bill = await session.get(Bill, bill_id)
    if bill is not None and text:
        bill.proposal_reason = text
        await session.flush()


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

# --- 본회의 표결 -----------------------------------------------------------------

async def upsert_vote_totals(session: AsyncSession, rows: list[ParsedVoteTotal]) -> None:
    """합계만 쓴다. 의원별 배열은 건드리지 않는다(따로 받아 set_member_votes 로 채운다)."""
    for row in rows:
        values = {
            "vote_date": row.vote_date,
            "member_total": row.member_total,
            "vote_total": row.vote_total,
            "yes": row.yes,
            "no": row.no,
            "abstain": row.abstain,
        }
        await session.execute(
            pg_insert(BillVote)
            .values(bill_id=row.bill_id, **values)
            .on_conflict_do_update(index_elements=[BillVote.bill_id], set_=values)
        )
    await session.flush()


async def member_ids(
    session: AsyncSession, rows: list[ParsedMemberVote], cache: dict[str, int]
) -> dict[str, int]:
    """의원 코드 → members.id. 처음 보는 의원만 한 번에 넣는다.

    `cache` 는 잡 하나 동안 의안끼리 나눠 쓴다 — 의안마다 같은 300명을 다시 찾지 않게.
    이름·지역구는 처음 본 값을 둔다(의원 코드는 대수 안에서 바뀌지 않는다).
    """
    missing = {r.member_code: r for r in rows if r.member_code not in cache}
    if missing:
        found = await session.execute(
            select(Member.member_code, Member.id).where(Member.member_code.in_(list(missing)))
        )
        cache.update(found.tuples().all())
        new = [r for code, r in missing.items() if code not in cache]
        if new:
            await session.execute(
                pg_insert(Member)
                .values(
                    [
                        {
                            "member_code": r.member_code,
                            "name": r.name,
                            "name_hanja": r.name_hanja,
                            "district": r.district,
                        }
                        for r in new
                    ]
                )
                .on_conflict_do_nothing(index_elements=[Member.member_code])
            )
            found = await session.execute(
                select(Member.member_code, Member.id).where(
                    Member.member_code.in_([r.member_code for r in new])
                )
            )
            cache.update(found.tuples().all())
    return cache


async def set_member_votes(
    session: AsyncSession,
    bill_id: str,
    rows: list[ParsedMemberVote],
    cache: dict[str, int] | None = None,
) -> None:
    """의원별 표결을 한 행의 배열 세 개로 쓴다 — 순서는 이름순(화면 정렬과 같게)."""
    ids = await member_ids(session, rows, {} if cache is None else cache)
    ordered = sorted(rows, key=lambda r: (r.name, r.member_code))
    vote = await session.get(BillVote, bill_id)
    if vote is None:
        return
    vote.member_ids = [ids[r.member_code] for r in ordered]
    vote.results = [r.result for r in ordered]
    vote.parties = [r.party or "" for r in ordered]
    await session.flush()


# --- 청원 ----------------------------------------------------------------------

async def upsert_petition(
    session: AsyncSession, row: ParsedPetition, pending: ParsedPendingPetition | None
) -> None:
    """접수목록 + 계류현황. 계류 중이면 처리결과를 아직 모르므로 detail_loaded 를 내린다
    — 계류현황에서 빠지는 날 상세를 받아 결과를 채운다."""
    values = {
        "petition_no": row.petition_no,
        "name": row.name,
        "kind": row.kind,
        "petitioner": row.petitioner,
        "introducer": row.introducer,
        "agree_count": row.agree_count,
        "received_date": row.received_date,
        "link_url": row.link_url,
        "pending": pending is not None,
    }
    if pending is not None:
        values |= {
            "committee": pending.committee,
            "committee_date": pending.committee_date,
            "detail_loaded": False,
        }
    stmt = pg_insert(Petition).values(
        petition_id=row.petition_id, **({"detail_loaded": False} | values)
    )
    await session.execute(
        stmt.on_conflict_do_update(index_elements=[Petition.petition_id], set_=values)
    )


async def apply_petition_detail(session: AsyncSession, detail: ParsedPetitionDetail) -> None:
    petition = await session.get(Petition, detail.petition_id)
    if petition is None:
        return
    petition.committee = detail.committee or petition.committee
    petition.committee_date = detail.committee_date or petition.committee_date
    petition.committee_result = detail.committee_result
    petition.committee_result_date = detail.committee_result_date
    petition.plenary_result = detail.plenary_result
    petition.plenary_date = detail.plenary_date
    petition.gov_transfer_date = detail.gov_transfer_date
    petition.detail_loaded = True
    await session.flush()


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
            error_message=redact(error)[:2000],
        )
    )
    await session.flush()
