"""관리자 페이지 API (/admin/*) — .docs/12 D절.

  /posts      시행분(kind=law) · 발의분(kind=bill)을 보고 채널별로 골라 올린다
              (텔레그램 DM 버튼과 같은 publish(), 캡션 수정 가능)
  /queue      올릴 목록 — 고친 본문까지 담아 두고 한 번에 차례로 올린다
  /overview   운영 현황 — 마지막 배치, 오늘 건수, 미해결 실패, DB 용량
  /history    채널별 게시 이력
  /social     스레드·인스타 토큰 상태 · 연결 해제
  /settings   재배포 없이 바꾸는 운영 설정 (app_settings → 배치가 기동 때 읽는다)

인증: JWT 로그인 + ADMIN_USER_IDS (app/auth.py admin_user).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.auth import admin_user
from app.clock import today_kst
from app.config import get_settings
from app.db import SessionDep
from app.models import (
    AISummary,
    Bill,
    BillVote,
    IngestFailure,
    Law,
    LawVersion,
    PostQueue,
    SocialPost,
    SocialToken,
    SyncRun,
)
from app.models.enums import ItemType
from app.notify.db_size import check_db_size
from app.notify.digest import (
    TELEGRAM,
    load_bill_items,
    load_items,
    load_target,
    load_vote_items,
    pending_channels,
    posted_channels,
    publish,
    resolve_stuck,
    vote_days,
)
from app.notify.social import LABELS, SPECS, load_posters
from app.notify.telegram import (
    VOTE_KEY,
    PostItem,
    Telegram,
    item_images,
    item_url,
    refresh_head,
    social_caption,
    telegram_dependency,
)
from app.routers.health import STALE_AFTER
from app.runtime_settings import (
    OVERRIDABLE,
    env_value,
    load_overrides,
    save_overrides,
    validate,
)

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])

CHANNEL_LABELS = {TELEGRAM: "텔레그램", "threads": "스레드", "instagram": "인스타그램"}


class QueueIn(BaseModel):
    channels: list[str] = Field(min_length=1)
    caption: str | None = Field(None, max_length=2200)  # 비우면 올릴 때의 기본 캡션
    album: bool = True


class QueuedOut(BaseModel):
    caption: str | None
    channels: list[str]
    album: bool


class AdminPostItem(BaseModel):
    kind: str  # law 시행 법령 / bill 발의 의안 / vote 본회의 표결
    key: str  # publish 대상 식별자 — 법령: version_id, 발의: bill_id, 표결: "vote:" + bill_id
    version_id: int | None  # 법령만
    law_id: str | None  # 법령만
    bill_id: str | None  # 의안만
    official_name: str
    law_type: str | None  # 법령만 (법률 · 대통령령 …)
    dept_name: str | None  # 법령만
    proposer: str | None  # 의안만 — "홍길동 의원 외 9인"
    committee: str | None  # 의안만 — 소관위 (회부 전이면 None)
    effective_date: date  # 법령 시행일 / 의안 발의일 / 표결일
    vote_result: str | None  # 표결만 — "본회의 통과" · "본회의 부결" · "재표결 부결"
    vote_counts: str | None  # 표결만 — "찬성 174 · 반대 84 · 기권 7 · 불참 34"
    easy_name: str | None
    one_liner: str | None
    impact: str | None  # life/business/public/formal — "생활 밀접만 보기" 필터
    url: str  # 사이트 상세
    image_url: str  # 카드 이미지(PNG) — 미리보기와 텔레그램·스레드가 같은 그림
    extra_image_url: str | None  # 함께 묶어 올릴 수 있는 둘째 장 (정당별 표결)
    caption: str  # SNS 기본 캡션(평문). 관리자가 고쳐서 보낼 수 있다
    posted: dict[str, datetime]  # {채널: 게시 시각} — 나간 채널만
    pending: dict[str, bool]  # 결과를 못 적은 채널 — True 확인 필요(끊김) / False 올리는 중
    queued: QueuedOut | None  # 올릴 목록에 담겨 있으면 저장한 내용


class AdminChannel(BaseModel):
    name: str
    label: str


class AdminPostsOut(BaseModel):
    day: date
    kind: str  # law | bill | vote — items 가 그날 시행분 · 발의분 · 표결분인지
    prev_day: date | None = None  # 표결만 — 바로 전 · 다음 표결일 (본회의는 가끔 열린다)
    next_day: date | None = None
    channels: list[AdminChannel]  # 지금 올릴 수 있는 채널 (토큰이 있는 SNS 만)
    items: list[AdminPostItem]


class QueueOut(BaseModel):
    channels: list[AdminChannel]
    items: list[AdminPostItem]  # 담은 순서 — 날짜 · 종류가 섞인다


class PublishIn(BaseModel):
    channels: list[str] = Field(min_length=1)
    caption: str | None = Field(None, max_length=2200)  # 비우면 기본 캡션
    album: bool = True  # 둘째 장이 있으면 묶어 올린다


class PublishOut(BaseModel):
    status: str  # posted / already_posted / failed / not_found
    channels: dict[str, bool]  # 이번에 시도한 채널별 성공 여부
    already: list[str]  # 이미 나가 있어 건너뛴 채널
    posted: dict[str, datetime]  # 처리 후 그 건의 전체 상태
    pending: dict[str, bool]


class ResolveIn(BaseModel):
    channel: str
    outcome: Literal["posted", "retry"]  # 올라가 있었다 / 안 올라가서 다시 올린다


class ResolveOut(BaseModel):
    posted: dict[str, datetime]
    pending: dict[str, bool]


async def _enabled_channels(session) -> list[AdminChannel]:
    names = [TELEGRAM, *(poster.name for poster in await load_posters(session))]
    return [AdminChannel(name=n, label=CHANNEL_LABELS.get(n, n)) for n in names]


async def _items_out(session, items: list[PostItem]) -> list[AdminPostItem]:
    settings = get_settings()
    keys = [i.key for i in items]
    done = await posted_channels(session, keys)
    pending = await pending_channels(session, keys)
    rows = await session.scalars(select(PostQueue).where(PostQueue.target.in_(keys)))
    queue = {row.target: row for row in rows}
    today = today_kst()
    return [
        AdminPostItem(
            kind=i.kind,
            key=i.key,
            version_id=i.version_id,
            law_id=i.law_id,
            bill_id=i.bill_id,
            official_name=i.official_name,
            law_type=i.law_type,
            dept_name=i.dept_name,
            proposer=i.proposer,
            committee=i.committee,
            effective_date=i.effective_date,
            vote_result=i.vote.result if i.vote else None,
            vote_counts=i.vote.counts if i.vote else None,
            easy_name=i.easy_name,
            one_liner=i.one_liner,
            impact=i.impact,
            url=item_url(settings.site_url, i),
            image_url=images[0],
            extra_image_url=images[1] if len(images) > 1 else None,
            caption=social_caption(i, today, settings.site_url),
            posted=done.get(i.key, {}),
            pending=pending.get(i.key, {}),
            queued=_queued_out(queue.get(i.key), i, today),
        )
        for i in items
        for images in [item_images(settings.site_url, i)]
    ]


def _queued_out(row: PostQueue | None, item: PostItem, today: date) -> QueuedOut | None:
    if row is None:
        return None
    # 며칠 전에 담은 것도 지금 올리면 나갈 글 그대로 보여 준다
    caption = refresh_head(row.caption, item, today) if row.caption else None
    return QueuedOut(caption=caption, channels=row.channels, album=row.album)


def _check_channels(channels: list[str]) -> None:
    unknown = [c for c in channels if c not in (TELEGRAM, *SPECS)]
    if unknown:
        raise HTTPException(422, f"모르는 채널: {', '.join(unknown)}")


@router.get("/posts", response_model=AdminPostsOut)
async def list_posts(
    session: SessionDep,
    day: Annotated[date | None, Query()] = None,
    kind: Annotated[Literal["law", "bill", "vote"], Query()] = "law",
) -> AdminPostsOut:
    """그날 시행분(law) · 발의분(bill) · 본회의 표결분(vote) 전부 + 채널별 게시 상태.

    날짜를 안 주면 오늘, 표결은 가장 최근 표결일.
    """
    before = after = None
    if kind == "vote":
        day, before, after = await vote_days(session, day)
    day = day or today_kst()
    if kind == "vote":
        items = await load_vote_items(session, day=day)
    elif kind == "bill":
        items = await load_bill_items(session, day=day)
    else:
        items = await load_items(session, day=day)
    return AdminPostsOut(
        day=day,
        kind=kind,
        prev_day=before,
        next_day=after,
        channels=await _enabled_channels(session),
        items=await _items_out(session, items),
    )


@router.post("/posts/{target}/publish", response_model=PublishOut)
async def publish_post(
    target: str,
    body: PublishIn,
    session: SessionDep,
    telegram: Annotated[Telegram, Depends(telegram_dependency)],
) -> PublishOut:
    """`target` 은 목록의 `key` — 법령은 version_id, 발의는 bill_id, 표결은 "vote:" + bill_id."""
    settings = get_settings()
    _check_channels(body.channels)
    if settings.is_prod and settings.telegram_mode == "stub" and TELEGRAM in body.channels:
        raise HTTPException(503, "TELEGRAM_MODE=stub")  # 운영에서 stub 이면 '발송됨'만 찍힌다

    caption = (body.caption or "").strip() or None
    result = await publish(
        session,
        telegram,
        settings,
        target,
        channels=set(body.channels),
        caption=caption,
        album=body.album,
    )
    if result.status == "not_found":
        raise HTTPException(404, "대상을 찾을 수 없어요.")
    done = await posted_channels(session, [target])
    pending = await pending_channels(session, [target])
    await _trim_queue(session, target, set(done.get(target, {})))
    return PublishOut(
        status=result.status,
        channels=result.channels,
        already=result.already,
        posted=done.get(target, {}),
        pending=pending.get(target, {}),
    )


@router.post("/posts/{target}/resolve", response_model=ResolveOut)
async def resolve_post(target: str, body: ResolveIn, session: SessionDep) -> ResolveOut:
    """도중에 끊겨 '확인 필요' 인 채널을 사람이 확인한 결과로 정리한다."""
    if body.channel not in (TELEGRAM, *SPECS):
        raise HTTPException(422, f"모르는 채널: {body.channel}")
    done = await resolve_stuck(session, target, body.channel, posted=body.outcome == "posted")
    if not done:
        raise HTTPException(409, "확인이 필요한 상태가 아니에요. 새로고침해 주세요.")
    posted = await posted_channels(session, [target])
    pending = await pending_channels(session, [target])
    await _trim_queue(session, target, set(posted.get(target, {})))
    return ResolveOut(posted=posted.get(target, {}), pending=pending.get(target, {}))


# --- 올릴 목록 -------------------------------------------------------------------
# 올리기는 화면이 /posts/{key}/publish 를 한 건씩 부른다 — 요청 하나가 300초 제한에 걸리지 않고
# 어디까지 올라갔는지 보인다.


async def _trim_queue(session, target: str, posted: set[str]) -> None:
    """올라간 채널은 목록에서 뺀다. 남은 채널이 없으면 목록에서 지운다."""
    row = await session.get(PostQueue, target, populate_existing=True)
    if row is None:
        return
    left = [c for c in row.channels if c not in posted]
    if left:
        row.channels = left
    else:
        await session.delete(row)
    await session.commit()


@router.get("/queue", response_model=QueueOut)
async def list_queue(session: SessionDep) -> QueueOut:
    keys = await session.scalars(
        select(PostQueue.target).order_by(PostQueue.created_at, PostQueue.target)
    )
    # 담은 뒤 원본이 지워진 건은 빠진다
    items = [item for key in keys.all() if (item := await load_target(session, key))]
    return QueueOut(
        channels=await _enabled_channels(session), items=await _items_out(session, items)
    )


@router.put("/queue/{target}", response_model=AdminPostItem)
async def put_queue(target: str, body: QueueIn, session: SessionDep) -> AdminPostItem:
    """목록에 담거나, 담아 둔 내용을 고친다 (순서는 처음 담은 때 그대로)."""
    _check_channels(body.channels)
    item = await load_target(session, target)
    if item is None:
        raise HTTPException(404, "대상을 찾을 수 없어요.")
    values = {
        "caption": (body.caption or "").strip() or None,
        "channels": list(dict.fromkeys(body.channels)),
        "album": body.album,
    }
    await session.execute(
        pg_insert(PostQueue)
        .values(target=item.key, **values)
        .on_conflict_do_update(index_elements=[PostQueue.target], set_=values)
    )
    await session.commit()
    return (await _items_out(session, [item]))[0]


@router.delete("/queue/{target}", status_code=204)
async def delete_queue(target: str, session: SessionDep) -> None:
    await session.execute(delete(PostQueue).where(PostQueue.target == target))
    await session.commit()


# --- 운영 현황 -------------------------------------------------------------------

JOBS = ("law_sync", "bill_sync", "ai_summary", "telegram_digest", "bill_refresh")
JOB_LABELS = {
    "law_sync": "법령 수집",
    "bill_sync": "의안 수집",
    "ai_summary": "AI 요약",
    "telegram_digest": "아침 발송",
    "bill_refresh": "의안 상태 갱신",
}


class RunOut(BaseModel):
    job_name: str
    label: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    fetched: int
    upserted: int
    failed: int
    error_message: str | None
    notes: list[str]


class FailureOut(BaseModel):
    id: int
    source: str
    source_id: str | None
    error_type: str | None
    error_message: str | None
    created_at: datetime


class TodayOut(BaseModel):
    day: date
    laws: int  # 오늘 시행
    laws_summarized: int  # 그중 AI 요약이 있는 것
    posted: dict[str, int]  # 채널별 게시 건수 (오늘 시행분)


class OverviewOut(BaseModel):
    now: datetime
    stale: bool  # 36시간 넘게 성공 기록이 없음
    latest: list[RunOut]  # 잡별 마지막 실행
    recent: list[RunOut]  # 최근 실행 10건
    today: TodayOut
    failures_unresolved: int
    failures: list[FailureOut]
    db_size_mb: float | None
    db_size_limit_mb: int
    env: dict[str, str]  # app_env · data_source · ai_provider · telegram_mode


def _run_out(run: SyncRun) -> RunOut:
    return RunOut(
        job_name=run.job_name,
        label=JOB_LABELS.get(run.job_name, run.job_name),
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        fetched=run.items_fetched or 0,
        upserted=run.items_upserted or 0,
        failed=run.items_failed or 0,
        error_message=run.error_message,
        notes=list((run.cursor_state or {}).get("notes") or []),
    )


@router.get("/overview", response_model=OverviewOut)
async def overview(session: SessionDep) -> OverviewOut:
    settings = get_settings()
    now = datetime.now(UTC)
    latest: list[RunOut] = []
    newest_success: datetime | None = None
    for job_name in JOBS:
        run = await session.scalar(
            select(SyncRun)
            .where(SyncRun.job_name == job_name)
            .order_by(SyncRun.started_at.desc())
            .limit(1)
        )
        if run is None:
            continue
        latest.append(_run_out(run))
        ok = run.status in ("success", "partial") and run.finished_at
        if ok and job_name != "telegram_digest":
            newest_success = max(newest_success or run.finished_at, run.finished_at)
    recent = (
        await session.execute(select(SyncRun).order_by(SyncRun.started_at.desc()).limit(10))
    ).scalars()

    day = today_kst()
    versions = (
        await session.execute(
            select(LawVersion.id, Law.law_id)
            .join(Law, Law.law_id == LawVersion.law_id)
            .where(LawVersion.effective_date == day)
        )
    ).all()
    law_ids = [law_id for _, law_id in versions]
    summarized = 0
    if law_ids:
        summarized = await session.scalar(
            select(func.count(func.distinct(AISummary.target_id))).where(
                AISummary.target_type == ItemType.law, AISummary.target_id.in_(law_ids)
            )
        )
    posted: dict[str, int] = {}
    if versions:
        rows = await session.execute(
            select(SocialPost.channel, func.count())
            .where(
                SocialPost.version_id.in_([vid for vid, _ in versions]),
                SocialPost.pending.is_(False),
            )
            .group_by(SocialPost.channel)
        )
        posted = {channel: count for channel, count in rows}

    unresolved = await session.scalar(
        select(func.count()).select_from(IngestFailure).where(~IngestFailure.resolved)
    )
    failures = (
        await session.execute(
            select(IngestFailure)
            .where(~IngestFailure.resolved)
            .order_by(IngestFailure.created_at.desc())
            .limit(20)
        )
    ).scalars()
    size, _ = await check_db_size(session, settings.db_size_limit_mb)

    return OverviewOut(
        now=now,
        stale=newest_success is None or (now - newest_success) > STALE_AFTER,
        latest=latest,
        recent=[_run_out(r) for r in recent],
        today=TodayOut(
            day=day, laws=len(versions), laws_summarized=summarized or 0, posted=posted
        ),
        failures_unresolved=unresolved or 0,
        failures=[
            FailureOut(
                id=f.id,
                source=f.source,
                source_id=f.source_id,
                error_type=f.error_type,
                error_message=(f.error_message or "")[:300] or None,
                created_at=f.created_at,
            )
            for f in failures
        ],
        db_size_mb=round(size / 1024 / 1024, 1) if size is not None else None,
        db_size_limit_mb=settings.db_size_limit_mb,
        env={
            "app_env": settings.app_env,
            "data_source": settings.data_source,
            "ai_provider": settings.ai_provider,
            "telegram_mode": settings.telegram_mode,
        },
    )


# --- 게시 이력 -------------------------------------------------------------------

class HistoryItem(BaseModel):
    kind: str  # law | bill | vote
    key: str  # PostItem.key — 법령: version_id, 발의: bill_id, 표결: "vote:" + bill_id
    version_id: int | None
    law_id: str | None
    bill_id: str | None
    official_name: str
    law_type: str | None  # 법령만
    effective_date: date  # 법령 시행일 / 의안 발의일 / 표결일
    channel: str
    post_id: str | None
    posted_at: datetime
    url: str


@router.get("/history", response_model=list[HistoryItem])
async def history(
    session: SessionDep,
    channel: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[HistoryItem]:
    settings = get_settings()
    # 법령 버전이든 의안이든 한 목록에 — 대상 열이 둘이라 outer join 으로 붙인다
    stmt = (
        select(SocialPost, LawVersion, Law, Bill, BillVote.vote_date)
        .outerjoin(LawVersion, LawVersion.id == SocialPost.version_id)
        .outerjoin(Law, Law.law_id == LawVersion.law_id)
        .outerjoin(Bill, Bill.bill_id == SocialPost.bill_id)
        .outerjoin(BillVote, BillVote.bill_id == SocialPost.bill_id)
        .where(SocialPost.pending.is_(False))
        .order_by(SocialPost.posted_at.desc())
        .limit(limit)
    )
    if channel:
        stmt = stmt.where(SocialPost.channel == channel)
    out = []
    site = settings.site_url.rstrip("/")
    for post, version, law, bill, vote_date in await session.execute(stmt):
        if bill is not None:
            voted = (bill.revote_date or vote_date) if post.is_vote else None
            out.append(
                HistoryItem(
                    kind="vote" if post.is_vote else "bill",
                    key=f"{VOTE_KEY}{bill.bill_id}" if post.is_vote else bill.bill_id,
                    version_id=None,
                    law_id=None,
                    bill_id=bill.bill_id,
                    official_name=bill.name,
                    law_type=None,
                    effective_date=voted or bill.propose_date,
                    channel=post.channel,
                    post_id=post.post_id,
                    posted_at=post.posted_at,
                    url=f"{site}/bill/{bill.bill_id}",
                )
            )
            continue
        if version is None or law is None:
            continue  # 대상이 지워진 기록 (CASCADE 로 같이 지워지므로 사실상 없다)
        on = None if version.is_current else version.effective_date
        url = f"{site}/law/{law.law_id}"
        out.append(
            HistoryItem(
                kind="law",
                key=str(version.id),
                version_id=version.id,
                law_id=law.law_id,
                bill_id=None,
                official_name=law.name,
                law_type=law.law_type,
                effective_date=version.effective_date,
                channel=post.channel,
                post_id=post.post_id,
                posted_at=post.posted_at,
                url=f"{url}?on={on.isoformat()}" if on else url,
            )
        )
    return out


# --- SNS 연결 ---------------------------------------------------------------------

class SocialStatus(BaseModel):
    provider: str
    label: str
    connected: bool
    user_id: str | None
    expires_at: datetime | None
    updated_at: datetime | None
    days_left: int | None


@router.get("/social", response_model=list[SocialStatus])
async def social_status(session: SessionDep) -> list[SocialStatus]:
    rows = {
        row.provider: row for row in (await session.execute(select(SocialToken))).scalars()
    }
    now = datetime.now(UTC)
    out = []
    for name in SPECS:
        row = rows.get(name)
        out.append(
            SocialStatus(
                provider=name,
                label=LABELS.get(name, name),
                connected=row is not None,
                user_id=row.user_id if row else None,
                expires_at=row.expires_at if row else None,
                updated_at=row.updated_at if row else None,
                days_left=(row.expires_at - now).days if row and row.expires_at else None,
            )
        )
    return out


@router.delete("/social/{provider}", status_code=204)
async def social_disconnect(provider: str, session: SessionDep) -> None:
    """토큰 행을 지운다 — 그 채널엔 더 올리지 않는다. 다시 연결은 social_auth CLI."""
    if provider not in SPECS:
        raise HTTPException(404, "모르는 채널")
    await session.execute(delete(SocialToken).where(SocialToken.provider == provider))
    await session.commit()


# --- 운영 설정 -------------------------------------------------------------------

class SettingOut(BaseModel):
    key: str
    label: str
    help: str
    kind: str  # choice | channels | int
    options: list[str]
    minimum: int
    maximum: int
    env_value: str  # 배포된 env 값
    value: str  # 지금 적용되는 값 (DB 가 있으면 DB)
    overridden: bool


class SettingsIn(BaseModel):
    values: dict[str, str | None]  # None 이면 env 값으로 되돌림


@router.get("/settings", response_model=list[SettingOut])
async def get_settings_(session: SessionDep) -> list[SettingOut]:
    settings = get_settings()
    db = await load_overrides(session)
    return [
        SettingOut(
            key=spec.key,
            label=spec.label,
            help=spec.help,
            kind=spec.kind,
            options=list(spec.options),
            minimum=spec.minimum,
            maximum=spec.maximum,
            env_value=env_value(settings, spec.key),
            value=db.get(spec.key, env_value(settings, spec.key)),
            overridden=spec.key in db,
        )
        for spec in OVERRIDABLE.values()
    ]


@router.put("/settings", response_model=list[SettingOut])
async def put_settings(body: SettingsIn, session: SessionDep) -> list[SettingOut]:
    clean: dict[str, str | None] = {}
    for key, value in body.values.items():
        if key not in OVERRIDABLE:
            raise HTTPException(422, f"바꿀 수 없는 설정: {key}")
        try:
            clean[key] = None if value is None else validate(key, value)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
    await save_overrides(session, clean)
    return await get_settings_(session)
