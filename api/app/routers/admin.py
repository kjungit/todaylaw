"""관리자 페이지 API (/admin/posts) — 시행분을 보고 채널별로 골라 올린다 (.docs/12 D절).

인증: JWT 로그인 + ADMIN_USER_IDS (app/auth.py admin_user). 텔레그램 DM 버튼과 같은 publish() 를
쓰되 채널을 지정하고, 관리자가 고친 캡션을 넘길 수 있다.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.auth import admin_user
from app.clock import today_kst
from app.config import get_settings
from app.db import SessionDep
from app.notify.digest import TELEGRAM, load_items, posted_channels, publish
from app.notify.social import SPECS, load_posters
from app.notify.telegram import (
    Telegram,
    item_capture_url,
    item_url,
    social_caption,
    telegram_dependency,
)

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])

CHANNEL_LABELS = {TELEGRAM: "텔레그램", "threads": "스레드", "instagram": "인스타그램"}


class AdminPostItem(BaseModel):
    version_id: int
    law_id: str
    official_name: str
    law_type: str | None
    dept_name: str | None
    effective_date: date
    easy_name: str | None
    one_liner: str | None
    url: str  # 사이트 상세
    image_url: str  # 카드 이미지(PNG) — 미리보기와 텔레그램·스레드가 같은 그림
    caption: str  # SNS 기본 캡션(평문). 관리자가 고쳐서 보낼 수 있다
    posted: dict[str, datetime]  # {채널: 게시 시각} — 나간 채널만


class AdminChannel(BaseModel):
    name: str
    label: str


class AdminPostsOut(BaseModel):
    day: date
    channels: list[AdminChannel]  # 지금 올릴 수 있는 채널 (토큰이 있는 SNS 만)
    items: list[AdminPostItem]


class PublishIn(BaseModel):
    channels: list[str] = Field(min_length=1)
    caption: str | None = Field(None, max_length=2200)  # 비우면 기본 캡션


class PublishOut(BaseModel):
    status: str  # posted / already_posted / failed / not_found
    channels: dict[str, bool]  # 이번에 시도한 채널별 성공 여부
    already: list[str]  # 이미 나가 있어 건너뛴 채널
    posted: dict[str, datetime]  # 처리 후 그 건의 전체 상태


async def _enabled_channels(session) -> list[AdminChannel]:
    names = [TELEGRAM, *(poster.name for poster in await load_posters(session))]
    return [AdminChannel(name=n, label=CHANNEL_LABELS.get(n, n)) for n in names]


@router.get("/posts", response_model=AdminPostsOut)
async def list_posts(
    session: SessionDep, day: Annotated[date | None, Query()] = None
) -> AdminPostsOut:
    """그날 시행분 전부 + 채널별 게시 상태. 기본은 오늘."""
    settings = get_settings()
    day = day or today_kst()
    items = await load_items(session, day=day)
    done = await posted_channels(session, [i.version_id for i in items])
    today = today_kst()
    return AdminPostsOut(
        day=day,
        channels=await _enabled_channels(session),
        items=[
            AdminPostItem(
                version_id=i.version_id,
                law_id=i.law_id,
                official_name=i.official_name,
                law_type=i.law_type,
                dept_name=i.dept_name,
                effective_date=i.effective_date,
                easy_name=i.easy_name,
                one_liner=i.one_liner,
                url=item_url(settings.site_url, i),
                image_url=item_capture_url(settings.site_url, i),
                caption=social_caption(i, today, settings.site_url),
                posted=done.get(i.version_id, {}),
            )
            for i in items
        ],
    )


@router.post("/posts/{version_id}/publish", response_model=PublishOut)
async def publish_post(
    version_id: int,
    body: PublishIn,
    session: SessionDep,
    telegram: Annotated[Telegram, Depends(telegram_dependency)],
) -> PublishOut:
    settings = get_settings()
    unknown = [c for c in body.channels if c not in (TELEGRAM, *SPECS)]
    if unknown:
        raise HTTPException(422, f"모르는 채널: {', '.join(unknown)}")
    if settings.is_prod and settings.telegram_mode == "stub" and TELEGRAM in body.channels:
        raise HTTPException(503, "TELEGRAM_MODE=stub")  # 운영에서 stub 이면 '발송됨'만 찍힌다

    caption = (body.caption or "").strip() or None
    result = await publish(
        session, telegram, settings, version_id, channels=set(body.channels), caption=caption
    )
    if result.status == "not_found":
        raise HTTPException(404, "대상을 찾을 수 없어요.")
    done = await posted_channels(session, [version_id])
    return PublishOut(
        status=result.status,
        channels=result.channels,
        already=result.already,
        posted=done.get(version_id, {}),
    )
