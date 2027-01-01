"""텔레그램 아침 요약 잡 + 관리자 선별 처리 (.docs/07 11절, SNS 는 .docs/12).

    uv run python -m app.ingest.run --job telegram_digest      # 매일 08:00 (요약 완료 후)

1. 채널에 '오늘 시행' 요약 1건 (법률 위주 10건 + 전체 보기 링크). 0건이면 보내지 않는다.
   스레드가 연결돼 있으면 같은 요약(짧은 판)을 글로 올린다 (인스타는 이미지 없는 글이 안 된다).
2. AUTO_POST_MODE 가 all/laws 면 오늘 시행분을 한 건씩 자동 게시 — AUTO_POST_CHANNELS 에 적힌
   채널(기본 텔레그램만)에 캡처 이미지와 캡션(법률 먼저, 건 사이 AUTO_POST_INTERVAL 초).
3. 남은 것(laws 모드의 시행령·규칙, 상한 초과분, 실패분)은 관리자 DM 에 '발송' 버튼으로.
   버튼을 누르면 웹훅(routers/telegram.py)이 publish() 를 호출해 텔레그램 + 연결된 SNS 에 올린다.
4. SNS 는 관리자 페이지(/admin/posts, routers/admin.py)에서 내용을 보고 채널별로 골라 올린다.
   발의 의안(load_bill_items)과 본회의 표결(load_vote_items)도 같은 화면에서 올린다 — 자동
   게시·아침 요약에는 넣지 않는다. 같은 법안이라도 발의 · 표결 소식을 따로 한 번씩 올릴 수 있다.

중복 발송 방지: 채널마다 social_posts (대상, channel) 행을 발송 직전에 INSERT 해 선점한다 —
배치 재실행·버튼 중복 탭·동시 클릭에도 한 번만 나간다. 실패하면 행을 지워 다시 올릴 수 있다.
law_versions.posted_at 은 텔레그램 발송 시각을 비추는 열(선별 DM 목록은 이게 NULL 인 건만).
"""

from __future__ import annotations

import asyncio
import html
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.assembly_queries import vote_tally
from app.clock import today_kst
from app.config import Settings
from app.ingest.jobs import JobResult, run_tracked
from app.models import AISummary, Bill, BillProposer, BillVote, Law, LawVersion, SocialPost
from app.models.enums import BillStatus, ItemType
from app.notify.social import (
    LABELS,
    SPECS,
    SocialPoster,
    load_posters,
    refresh_expiring_tokens,
)
from app.notify.telegram import (
    VOTE_KEY,
    PostItem,
    Telegram,
    VoteNews,
    candidates_message,
    day_url,
    digest_social_text,
    digest_text,
    item_images,
    post_caption,
    refresh_head,
    social_caption,
)
from app.parsers.assembly import REVOTE_FAILED
from app.queries import enacted_laws

TELEGRAM = "telegram"


async def load_items(
    session: AsyncSession,
    *,
    day: date | None = None,
    version_id: int | None = None,
    unposted_only: bool = False,
) -> list[PostItem]:
    stmt = (
        select(LawVersion, Law, AISummary)
        .join(Law, Law.law_id == LawVersion.law_id)
        .outerjoin(
            AISummary,
            (AISummary.target_type == ItemType.law) & (AISummary.target_id == Law.law_id),
        )
        .order_by(LawVersion.effective_date, Law.name, AISummary.created_at.desc())
    )
    if day is not None:
        stmt = stmt.where(LawVersion.effective_date == day)
    if version_id is not None:
        stmt = stmt.where(LawVersion.id == version_id)
    if unposted_only:
        stmt = stmt.where(LawVersion.posted_at.is_(None))

    items: dict[int, PostItem] = {}
    for version, law, summary in await session.execute(stmt):
        if version.id in items:
            continue  # 요약이 prompt_version 별로 여러 개면 최신 하나만
        items[version.id] = PostItem(
            version_id=version.id,
            law_id=law.law_id,
            official_name=law.name,
            law_type=law.law_type,
            dept_name=law.dept_name,
            effective_date=version.effective_date,
            easy_name=summary.easy_name if summary else None,
            one_liner=summary.one_liner if summary else None,
            impact=summary.impact if summary else None,
            is_current=version.is_current,
            keywords=_keywords(summary),
        )
    return list(items.values())


async def load_bill_items(
    session: AsyncSession, *, day: date | None = None, bill_id: str | None = None
) -> list[PostItem]:
    """발의 의안 후보 — 그날 발의분(또는 한 건). 관리자 게시 관리에서만 쓴다."""
    stmt = (
        select(Bill, AISummary)
        .outerjoin(
            AISummary,
            (AISummary.target_type == ItemType.bill) & (AISummary.target_id == Bill.bill_id),
        )
        .order_by(Bill.propose_date, Bill.name, AISummary.created_at.desc())
    )
    if day is not None:
        stmt = stmt.where(Bill.propose_date == day)
    if bill_id is not None:
        stmt = stmt.where(Bill.bill_id == bill_id)

    items: dict[str, PostItem] = {}
    for bill, summary in await session.execute(stmt):
        if bill.bill_id in items:
            continue  # 요약이 여러 버전이면 최신 하나만
        items[bill.bill_id] = _bill_post(bill, summary, "bill", bill.propose_date)
    await _attach_proposers(session, items)
    return list(items.values())


def _bill_post(bill: Bill, summary: AISummary | None, kind: str, day: date) -> PostItem:
    return PostItem(
        kind=kind,
        version_id=None,
        law_id=None,
        bill_id=bill.bill_id,
        official_name=bill.name,
        law_type=None,
        dept_name=None,
        effective_date=day,
        easy_name=summary.easy_name if summary else None,
        one_liner=summary.one_liner if summary else None,
        impact=summary.impact if summary else None,
        proposer=bill.proposer,
        committee=bill.committee,
        keywords=_keywords(summary),
    )


# 다시 표결한 법안은 그날이 새 소식이다
_VOTE_DAY = func.coalesce(Bill.revote_date, BillVote.vote_date)


async def load_vote_items(
    session: AsyncSession, *, day: date | None = None, bill_id: str | None = None
) -> list[PostItem]:
    """본회의 표결 소식 후보 — 그날 표결분(또는 한 건). 통과와 부결을 모두 담는다."""
    stmt = (
        select(Bill, BillVote, AISummary)
        .join(BillVote, BillVote.bill_id == Bill.bill_id)
        .outerjoin(
            AISummary,
            (AISummary.target_type == ItemType.bill) & (AISummary.target_id == Bill.bill_id),
        )
        .where(BillVote.vote_date.is_not(None))
        .order_by(Bill.name, Bill.bill_id, AISummary.created_at.desc())
    )
    if day is not None:
        stmt = stmt.where(_VOTE_DAY == day)
    if bill_id is not None:
        stmt = stmt.where(Bill.bill_id == bill_id)

    rows = {}
    for bill, vote, summary in await session.execute(stmt):
        rows.setdefault(bill.bill_id, (bill, vote, summary))
    laws = await enacted_laws(session, [bill for bill, _, _ in rows.values()])
    items: dict[str, PostItem] = {}
    for key, (bill, vote, summary) in rows.items():
        item = _bill_post(bill, summary, "vote", bill.revote_date or vote.vote_date)
        tally = vote_tally(vote)
        item.vote = VoteNews(
            first_date=vote.vote_date,
            yes=tally.yes,
            no=tally.no,
            abstain=tally.abstain,
            absent=tally.absent,
            passed=bill.status != BillStatus.rejected and bill.revote_result != REVOTE_FAILED,
            revoted=bill.revote_date is not None,
            amended=bill.raw_proc_result == "수정가결",
            has_parties=bool(vote.member_ids),
            promulgated=bill.promulgation_date is not None,
            starts=laws[key][1] if key in laws else None,
        )
        items[key] = item
    await _attach_proposers(session, items)
    return list(items.values())


async def vote_days(
    session: AsyncSession, day: date | None
) -> tuple[date | None, date | None, date | None]:
    """(볼 날짜, 그 전 표결일, 그 다음 표결일). 본회의는 가끔 열린다 — 날짜가 없으면 가장 최근."""
    base = select(func.max(_VOTE_DAY)).select_from(Bill).join(BillVote)
    if day is None:
        day = await session.scalar(base)
    if day is None:
        return None, None, None
    before = await session.scalar(base.where(_VOTE_DAY < day))
    after = await session.scalar(
        select(func.min(_VOTE_DAY)).select_from(Bill).join(BillVote).where(_VOTE_DAY > day)
    )
    return day, before, after


def _keywords(summary: AISummary | None) -> tuple[str, ...]:
    return tuple(w for w in (summary.keywords or "").split(",") if w) if summary else ()


async def _attach_proposers(session: AsyncSession, items: dict[str, PostItem]) -> None:
    """대표발의 의원 이름과 발의자 정당(인원 많은 순)을 붙인다 — SNS 해시태그용."""
    if not items:
        return
    rows = await session.execute(
        select(
            BillProposer.bill_id,
            BillProposer.member_name,
            BillProposer.party,
            BillProposer.is_primary,
        )
        .where(BillProposer.bill_id.in_(items))
        .order_by(BillProposer.id)
    )
    members: dict[str, list[str]] = {}
    parties: dict[str, dict[str, int]] = {}
    for bill_id, name, party, primary in rows:
        if primary:
            members.setdefault(bill_id, []).append(name)
        if party and party != "무소속":
            counts = parties.setdefault(bill_id, {})
            counts[party] = counts.get(party, 0) + 1
    for bill_id, item in items.items():
        item.members = tuple(dict.fromkeys(members.get(bill_id, [])))
        counts = parties.get(bill_id, {})
        item.parties = tuple(sorted(counts, key=lambda p: -counts[p]))


async def load_target(session: AsyncSession, key: str) -> PostItem | None:
    """관리자 API 의 대상 식별자(PostItem.key) → 후보 한 건."""
    if key.isdigit():
        items = await load_items(session, version_id=int(key))
    elif key.startswith(VOTE_KEY):
        items = await load_vote_items(session, bill_id=key.removeprefix(VOTE_KEY))
    else:
        items = await load_bill_items(session, bill_id=key)
    return items[0] if items else None


async def telegram_digest(
    session: AsyncSession,
    telegram: Telegram,
    settings: Settings,
    today: date | None = None,
    social: list[SocialPoster] | None = None,
) -> JobResult:
    day = today or today_kst()
    async with run_tracked(session, "telegram_digest") as tracker:
        result = tracker.result
        if social is None:
            # 토큰 갱신은 하루 한 번 여기서 — 60일 토큰이 조용히 죽는 걸 막는다
            result.notes.extend(await refresh_expiring_tokens(session))
            social = await load_posters(session)

        items = await load_items(session, day=day)
        result.fetched = len(items)
        if not items:
            result.notes.append(f"{day}: 시행 0건 → 발송하지 않음")
            await session.commit()
            return result

        summary = settings.morning_summary == "on"
        if not summary:
            result.notes.append("아침 요약 글 끔 → 채널·SNS 엔 고른 것만")
        elif await telegram.send_message(
            settings.telegram_channel_id, digest_text(day, items, settings.site_url)
        ):
            result.upserted += 1
        else:
            result.failed += 1  # 로그는 클라이언트가 남겼다. 본 서비스엔 영향 없음.

        for poster in social:
            if not summary or not poster.text_posts:
                continue
            posted = await poster.post_text(
                digest_social_text(day, items, settings.site_url),
                link=day_url(settings.site_url, day),
            )
            label = LABELS.get(poster.name, poster.name)
            result.notes.append(f"{label} 아침 요약 {'게시' if posted else '실패'}")
            if not posted:
                result.failed += 1

        if settings.auto_post_mode != "off":
            result.notes.extend(await auto_post(session, telegram, settings, day, social))

        candidates = await load_items(session, day=day, unposted_only=True)
        if settings.telegram_admin_chat_id is None:
            result.notes.append("TELEGRAM_ADMIN_CHAT_ID 미설정 → 선별 DM 생략")
        elif candidates:
            text, keyboard = candidates_message(day, candidates)
            if await telegram.send_message(settings.telegram_admin_chat_id, text, keyboard):
                result.upserted += 1
            else:
                result.failed += 1
        await session.commit()
        return result


def pick_auto(items: list[PostItem], mode: str, limit: int) -> list[PostItem]:
    """자동 게시 대상 — 법률 먼저, laws 모드는 법률만, 상한까지."""
    laws = [i for i in items if i.law_type == "법률"]
    rest = [] if mode == "laws" else [i for i in items if i.law_type != "법률"]
    return (laws + rest)[:limit]


async def auto_post(
    session: AsyncSession,
    telegram: Telegram,
    settings: Settings,
    day: date,
    social: list[SocialPoster],
) -> list[str]:
    """오늘 시행분을 한 건씩 채널 + SNS 에 올린다. 돌려주는 값은 보고용 메모."""
    candidates = await load_items(session, day=day, unposted_only=True)
    targets = pick_auto(candidates, settings.auto_post_mode, settings.auto_post_limit)
    channels = set(settings.auto_post_channel_list)
    posted = failed = 0
    per_channel: dict[str, int] = {}
    for n, item in enumerate(targets):
        if n:
            await asyncio.sleep(settings.auto_post_interval)
        outcome = await publish(
            session, telegram, settings, item.version_id, social=social, channels=channels
        )
        if outcome.status == "posted":
            posted += 1
            for name, ok in outcome.social.items():
                per_channel[name] = per_channel.get(name, 0) + int(ok)
        elif outcome.status == "failed":
            failed += 1
    parts = [f"자동 게시 {posted}건 (대상 {len(targets)}/{len(candidates)}건)"]
    parts += [f"{LABELS.get(k, k)} {v}건" for k, v in per_channel.items()]
    if failed:
        parts.append(f"텔레그램 실패 {failed}건 → 관리자 DM 으로")
    return [" · ".join(parts)]


@dataclass(slots=True)
class PublishResult:
    """status: posted / already_posted / not_found / failed.

    channels: 이번에 시도한 채널별 성공 여부(텔레그램 포함). already: 이미 나가 있어 건너뛴 채널.
    """

    status: str
    channels: dict[str, bool] = field(default_factory=dict)
    already: list[str] = field(default_factory=list)

    @property
    def social(self) -> dict[str, bool]:
        """SNS 채널만 — 텔레그램 결과는 status 가 말한다."""
        return {k: v for k, v in self.channels.items() if k != TELEGRAM}

    def answer(self, base: str) -> str:
        """버튼 알림 문구 — SNS 결과를 뒤에 붙인다 (예: '… · 스레드 ✅ · 인스타 ❌')."""
        parts = [f"{LABELS.get(k, k)} {'✅' if ok else '❌'}" for k, ok in self.social.items()]
        return " · ".join([base, *parts])


def _target(item: PostItem) -> dict[str, Any]:
    """social_posts 에서 이 건을 가리키는 열 — 법령은 version_id, 의안은 bill_id + 발의/표결."""
    if item.kind == "law":
        return {"version_id": item.version_id}
    return {"bill_id": item.bill_id, "is_vote": item.kind == "vote"}


def _target_where(item: PostItem):
    if item.kind != "law":
        return and_(
            SocialPost.bill_id == item.bill_id, SocialPost.is_vote.is_(item.kind == "vote")
        )
    return SocialPost.version_id == item.version_id


async def _claim(session: AsyncSession, item: PostItem, channel: str) -> bool:
    """(대상, 채널) 행을 먼저 넣어 선점한다. 이미 있으면 False — 동시 클릭·재실행에도 한 번만."""
    constraint = "uq_social_post" if item.kind == "law" else "uq_social_post_bill"
    claimed = await session.scalar(
        pg_insert(SocialPost)
        .values(channel=channel, pending=True, **_target(item))
        .on_conflict_do_nothing(constraint=constraint)
        .returning(SocialPost.id)
    )
    if claimed is not None and channel == TELEGRAM and item.kind == "law":
        await session.execute(
            update(LawVersion)
            .where(LawVersion.id == item.version_id)
            .values(is_featured=True, featured_at=func.now(), posted_at=func.now())
        )
    await session.commit()  # 선점을 먼저 확정한다
    return claimed is not None


async def _release(session: AsyncSession, item: PostItem, channel: str) -> None:
    """발송 실패 → 선점을 풀어 다시 올릴 수 있게 한다 (선별 기록 is_featured 는 남긴다)."""
    await session.execute(
        delete(SocialPost).where(_target_where(item), SocialPost.channel == channel)
    )
    if channel == TELEGRAM and item.kind == "law":
        await session.execute(
            update(LawVersion).where(LawVersion.id == item.version_id).values(posted_at=None)
        )
    await session.commit()


async def _record(session: AsyncSession, item: PostItem, channel: str, post_id: Any) -> None:
    """게시 성공 → 완료로 바꾼다. 게시물 ID 는 있으면 같이 적는다."""
    values: dict[str, Any] = {"pending": False}
    if post_id is not None:
        values["post_id"] = str(post_id)[:100]
    await session.execute(
        update(SocialPost)
        .where(_target_where(item), SocialPost.channel == channel)
        .values(**values)
    )
    await session.commit()


# 이보다 오래 pending 이면 도중에 끊긴 것으로 본다 — Cloud Run 요청 제한(300초)보다 길게.
STUCK_AFTER = timedelta(minutes=6)


async def pending_channels(session: AsyncSession, keys: list[str]) -> dict[str, dict[str, bool]]:
    """대상별 {채널: 끊긴 것으로 보이나}. False 는 아직 올리는 중."""
    cutoff = await session.scalar(select(func.now())) - STUCK_AFTER
    result: dict[str, dict[str, bool]] = {}
    for key, channel, posted_at, pending in await _channel_rows(session, keys):
        if pending:
            result.setdefault(key, {})[channel] = posted_at < cutoff
    return result


async def resolve_stuck(session: AsyncSession, key: str, channel: str, *, posted: bool) -> bool:
    """끊긴 게시를 사람이 확인한 결과로 정리한다. 끊긴 상태가 아니면 건드리지 않고 False.

    posted=True 실제로는 올라가 있었다 → 완료 / False 안 올라갔다 → 선점을 풀어 다시 올릴 수 있게.
    """
    item = await load_target(session, key)
    if item is None:
        return False
    stuck = (
        _target_where(item),
        SocialPost.channel == channel,
        SocialPost.pending.is_(True),
        SocialPost.posted_at < func.now() - STUCK_AFTER,
    )
    if posted:
        stmt = update(SocialPost).where(*stuck).values(pending=False).returning(SocialPost.id)
    else:
        stmt = delete(SocialPost).where(*stuck).returning(SocialPost.id)
    changed = await session.scalar(stmt)
    if changed is not None and not posted and channel == TELEGRAM and item.kind == "law":
        await session.execute(
            update(LawVersion).where(LawVersion.id == item.version_id).values(posted_at=None)
        )
    await session.commit()
    return changed is not None


async def posted_channels(
    session: AsyncSession, keys: list[str]
) -> dict[str, dict[str, datetime]]:
    """대상별 {채널: 게시 시각}, 키는 PostItem.key.

    관리자 페이지가 ✅ 표시에 쓴다. 올리는 중이거나 끊긴 것은 빼고 실제로 나간 것만.
    """
    result: dict[str, dict[str, datetime]] = {}
    for key, channel, posted_at, pending in await _channel_rows(session, keys):
        if not pending:
            result.setdefault(key, {})[channel] = posted_at
    return result


async def _channel_rows(
    session: AsyncSession, keys: list[str]
) -> list[tuple[str, str, datetime, bool]]:
    """(대상 키, 채널, 시각, pending) — 선점된 것까지 전부."""
    version_ids = [int(k) for k in keys if k.isdigit()]
    vote_ids = [k.removeprefix(VOTE_KEY) for k in keys if k.startswith(VOTE_KEY)]
    bill_ids = [k for k in keys if not k.isdigit() and not k.startswith(VOTE_KEY)]
    out: list[tuple[str, str, datetime, bool]] = []
    for prefix, column, ids, is_vote in (
        ("", SocialPost.version_id, version_ids, False),
        ("", SocialPost.bill_id, bill_ids, False),
        (VOTE_KEY, SocialPost.bill_id, vote_ids, True),
    ):
        if not ids:
            continue
        rows = await session.execute(
            select(column, SocialPost.channel, SocialPost.posted_at, SocialPost.pending).where(
                column.in_(ids), SocialPost.is_vote.is_(is_vote)
            )
        )
        out += [(f"{prefix}{key}", channel, at, pending) for key, channel, at, pending in rows]
    return out


async def publish(
    session: AsyncSession,
    telegram: Telegram,
    settings: Settings,
    target: int | str,
    social: list[SocialPoster] | None = None,
    channels: set[str] | None = None,
    caption: str | None = None,
    album: bool = True,
) -> PublishResult:
    """한 건을 고른 채널에 올린다. 채널마다 따로 선점·기록하므로 나중에 다른 채널만 더 올릴 수 있다.

    target 은 PostItem.key — 법령 버전 id(int 또는 숫자 문자열) · bill_id · "vote:" + bill_id.
    그림이 두 장인 것(표결)은 묶어 올린다. album=False 면 첫 장만.
    channels 가 None 이면 텔레그램 + 연결된 SNS 전부(DM 버튼). caption 은 관리자가 고쳐 쓴 문구 —
    없으면 기본 캡션(텔레그램은 HTML, SNS 는 해시태그 포함 평문).
    텔레그램이 먼저다 — 실패하면 선점을 풀고 SNS 는 시도하지 않는다(다시 누르면 전부 다시).
    SNS 가 실패하면 그 채널 선점만 풀어 관리자 페이지에서 다시 올릴 수 있게 한다.
    """
    if social is None:
        social = await load_posters(session)
    posters = {poster.name: poster for poster in social}
    if channels is None:
        channels = {TELEGRAM, *posters}

    item = await load_target(session, str(target))
    if item is None:
        return PublishResult("not_found")
    today = today_kst()
    if caption:
        caption = refresh_head(caption, item, today)

    # 올리는 중이거나 끊긴 것도 선점된 것이다 — 확인 없이 다시 올리지 않는다
    done = {channel for _, channel, _, _ in await _channel_rows(session, [item.key])}
    already = [c for c in (TELEGRAM, *SPECS) if c in channels and c in done]
    todo = [c for c in (TELEGRAM, *SPECS) if c in channels and c not in already]
    if not todo:
        return PublishResult("already_posted", already=already)

    def images_for(fmt: str | None) -> list[str]:
        images = item_images(settings.site_url, item, fmt)
        return images if album else images[:1]

    result = PublishResult("posted", already=already)
    if TELEGRAM in todo:
        if not await _claim(session, item, TELEGRAM):
            return PublishResult("already_posted", already=[*already, TELEGRAM])
        text = html.escape(caption, quote=False) if caption else None
        text = text or post_caption(item, today, settings.site_url)
        images = images_for(None)
        if len(images) > 1:
            sent = await telegram.send_album(settings.telegram_channel_id, images, text)
        else:
            sent = await telegram.send_photo(settings.telegram_channel_id, images[0], text)
        if sent is None:
            await _release(session, item, TELEGRAM)
            return PublishResult("failed", {TELEGRAM: False}, already)
        message = sent.get("result") or {}
        if isinstance(message, list):  # 묶음은 메시지 여러 개로 온다 — 글이 달린 첫 장을 적는다
            message = message[0] if message else {}
        await _record(session, item, TELEGRAM, message.get("message_id"))
        result.channels[TELEGRAM] = True

    text = caption or social_caption(item, today, settings.site_url)
    for name in todo:
        if name == TELEGRAM:
            continue
        poster = posters.get(name)
        if poster is None:
            result.channels[name] = False  # 토큰이 없는 채널 — 관리자 페이지엔 애초에 안 보인다
            continue
        if not await _claim(session, item, name):
            result.already.append(name)
            continue
        images = images_for(poster.image_format)
        if len(images) > 1:
            post_id = await poster.post_album(images, text)
        else:
            post_id = await poster.post_image(images[0], text)
        if post_id is None:
            await _release(session, item, name)
        else:
            await _record(session, item, name, post_id)
        result.channels[name] = post_id is not None

    if result.channels and not any(result.channels.values()):
        result.status = "failed"
    return result
