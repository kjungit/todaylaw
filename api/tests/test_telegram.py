"""텔레그램 채널 포스팅 (.docs/07 11절) — stub 클라이언트로 발송 내용을 검증한다."""

from __future__ import annotations

from datetime import date

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import get_settings
from app.db import get_session
from app.ingest.fixture import FixtureLawClient
from app.ingest.jobs import law_sync
from app.main import app
from app.models import LawVersion
from app.notify.digest import telegram_digest
from app.notify.telegram import (
    DIGEST_LIMIT,
    PostItem,
    StubTelegram,
    digest_text,
    mark_posted,
    pick_digest,
    telegram_dependency,
)

DAY = date(2026, 9, 21)  # 자동차관리법(법률) + 시행규칙 + 직제 시행규칙
ADMIN = 4242
SECRET = "s3cret"


@pytest.fixture
def settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "telegram_admin_chat_id", ADMIN)
    monkeypatch.setattr(s, "telegram_webhook_secret", SECRET)
    monkeypatch.setattr(s, "site_url", "https://todaylaw.kr")
    monkeypatch.setattr(s, "auto_post_mode", "off")  # 여기선 관리자 선별 흐름을 본다
    return s


@pytest_asyncio.fixture
async def synced(session, fixtures_dir):
    await law_sync(session, FixtureLawClient(fixtures_dir), ["20260901~20260930"])
    return session


async def _version_id(session, law_id: str) -> int:
    return await session.scalar(
        select(LawVersion.id).where(
            LawVersion.law_id == law_id, LawVersion.effective_date == DAY
        )
    )


# --- 메시지 ------------------------------------------------------------------

def _item(n: int, kind: str) -> PostItem:
    return PostItem(
        version_id=n, law_id=f"{n:06}", official_name=f"법{n}", law_type=kind,
        dept_name=None, effective_date=DAY,
    )


def test_digest_prefers_laws_and_caps_at_ten():
    items = [_item(i, "부령") for i in range(8)] + [_item(100 + i, "법률") for i in range(5)]
    picked = pick_digest(items)
    assert len(picked) == DIGEST_LIMIT
    assert [p.law_type for p in picked[:5]] == ["법률"] * 5


def test_digest_text_escapes_html_and_links_full_list():
    item = _item(1, "법률")
    item.official_name = "A<B> 법"
    text = digest_text(DAY, [item], "https://todaylaw.kr")
    assert "A&lt;B&gt; 법" in text
    assert "https://todaylaw.kr/law/000001" in text
    assert "전체 1건 보기" in text and "https://todaylaw.kr/date/2026-09-21" in text


def test_mark_posted_replaces_only_pressed_button():
    keyboard = {"inline_keyboard": [
        [{"text": "발송 1. 갑법", "callback_data": "post:1"}],
        [{"text": "발송 2. 을법", "callback_data": "post:2"}],
    ]}
    rows = mark_posted(keyboard, "post:2")["inline_keyboard"]
    assert rows[0][0]["callback_data"] == "post:1"
    assert rows[1][0] == {"text": "✅ 발송됨 2. 을법", "callback_data": "noop"}


# --- 아침 요약 잡 ---------------------------------------------------------------

async def test_digest_sends_summary_and_admin_candidates(synced, settings):
    stub = StubTelegram()
    result = await telegram_digest(synced, stub, settings, DAY)
    assert result.upserted == 2
    channel, admin = stub.sent
    assert channel["chat_id"] == settings.telegram_channel_id
    assert "📅 9월 21일 오늘부터 시행 (법률 1건)" in channel["text"]
    assert "전체 3건 보기" in channel["text"]
    assert admin["chat_id"] == ADMIN
    assert len(admin["reply_markup"]["inline_keyboard"]) == 3


async def test_digest_skips_when_nothing_takes_effect(synced, settings):
    stub = StubTelegram()
    result = await telegram_digest(synced, stub, settings, date(2026, 9, 22))
    assert stub.sent == []
    assert "발송하지 않음" in result.notes[0]


# --- 웹훅 (관리자 선별) --------------------------------------------------------

@pytest_asyncio.fixture
async def webhook(synced, settings):
    stub = StubTelegram()

    async def _session():
        yield synced

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[telegram_dependency] = lambda: stub
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:

        async def press(version_id: int, sender: int = ADMIN, secret: str | None = SECRET):
            headers = {"X-Telegram-Bot-Api-Secret-Token": secret} if secret else {}
            return await client.post(
                "/api/telegram/webhook",
                headers=headers,
                json={
                    "update_id": 1,
                    "callback_query": {
                        "id": "cb1",
                        "from": {"id": sender},
                        "data": f"post:{version_id}",
                        "message": {
                            "message_id": 7,
                            "chat": {"id": ADMIN},
                            "reply_markup": {"inline_keyboard": [[{
                                "text": "발송 1. 자동차관리법",
                                "callback_data": f"post:{version_id}",
                            }]]},
                        },
                    },
                },
            )

        yield press, stub, synced
    app.dependency_overrides.clear()


async def test_webhook_rejects_bad_secret_and_non_admin(webhook):
    press, stub, session = webhook
    vid = await _version_id(session, "901766")
    assert (await press(vid, secret=None)).status_code == 403
    assert (await press(vid, secret="wrong")).status_code == 403
    assert (await press(vid, sender=9999)).status_code == 403
    photos = [s for s in stub.sent if s["method"] == "sendPhoto"]
    assert photos == [], "누구나 포스팅할 수 있으면 안 된다"


async def test_admin_press_posts_once(webhook):
    press, stub, session = webhook
    vid = await _version_id(session, "901766")

    first = await press(vid)
    assert first.json() == {"status": "posted"}
    photos = [s for s in stub.sent if s["method"] == "sendPhoto"]
    assert len(photos) == 1
    assert photos[0]["photo"] == "https://todaylaw.kr/api/capture?type=law&id=901766"
    assert "https://todaylaw.kr/law/901766" in photos[0]["caption"]
    edited = next(s for s in stub.sent if s["method"] == "editMessageReplyMarkup")
    assert edited["reply_markup"]["inline_keyboard"][0][0]["text"].startswith("✅ 발송됨")

    second = await press(vid)  # 버튼 중복 탭
    assert second.json() == {"status": "already_posted"}
    assert len([s for s in stub.sent if s["method"] == "sendPhoto"]) == 1

    version = await session.get(LawVersion, vid)
    await session.refresh(version)
    assert version.is_featured and version.posted_at is not None


async def test_failed_send_releases_claim(webhook):
    press, stub, session = webhook
    vid = await _version_id(session, "901766")
    stub.fail = True
    assert (await press(vid)).json() == {"status": "failed"}
    version = await session.get(LawVersion, vid)
    await session.refresh(version)
    assert version.posted_at is None, "실패하면 다시 누를 수 있어야 한다"
    assert version.is_featured, "선별 기록은 남긴다 (나중에 자동 분류 학습 데이터)"


def test_links_point_to_that_days_version_when_not_current():
    """조항별로 나중에 시행되는 버전이 있으면 오늘 버전은 현행이 아니다 — 링크가 오늘 버전으로."""
    current = _item(1, "법률")
    later = _item(2, "법률")
    later.is_current = False
    text = digest_text(DAY, [current, later], "https://x.kr")
    assert "https://x.kr/law/000001\n" in text + "\n"
    assert f"https://x.kr/law/000002?on={DAY.isoformat()}" in text


async def test_prod_stub_mode_refuses_webhook(webhook, monkeypatch):
    """운영에서 stub 이면 발송 없이 '발송됨'만 찍히므로 받지 않는다."""
    press, stub, session = webhook
    monkeypatch.setattr(get_settings(), "app_env", "prod")
    vid = await _version_id(session, "901766")
    assert (await press(vid)).status_code == 503
    assert stub.sent == []
