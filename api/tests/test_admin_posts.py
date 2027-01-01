"""관리자 페이지 API (/api/admin/posts) — 채널별 선별 게시."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from app.auth import upsert_user
from app.config import get_settings
from app.db import get_session
from app.ingest.fixture import FixtureAssemblyClient, FixtureLawClient
from app.ingest.jobs import bill_sync, law_sync, vote_sync
from app.main import app
from app.models import Bill, LawVersion, SocialPost
from app.notify.digest import telegram_digest
from app.notify.social import StubSocial, load_posters, save_token
from app.notify.telegram import StubTelegram, telegram_dependency

DAY = date(2026, 9, 21)
LAW = "901766"


@pytest_asyncio.fixture
async def synced(session, fixtures_dir):
    await law_sync(session, FixtureLawClient(fixtures_dir), ["20260901~20260930"])
    return session


@pytest_asyncio.fixture
async def client(synced, monkeypatch):
    admin = await upsert_user(synced, "dev", "boss", "boss")
    await synced.commit()
    settings = get_settings()
    monkeypatch.setattr(settings, "admin_user_ids", f" {admin.id} ")
    monkeypatch.setattr(settings, "site_url", "https://todaylaw.kr")
    monkeypatch.setattr(settings, "auto_post_mode", "off")
    telegram = StubTelegram()
    threads = StubSocial("threads")

    async def _session():
        yield synced

    async def _posters(_session):
        return [threads]

    monkeypatch.setattr("app.notify.digest.load_posters", _posters)
    monkeypatch.setattr("app.routers.admin.load_posters", _posters)
    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[telegram_dependency] = lambda: telegram
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c, telegram, threads, synced
    app.dependency_overrides.clear()


def _as(user: str) -> dict[str, str]:
    return {"X-Dev-User": user}


async def _vid(session, law_id: str = LAW) -> int:
    return await session.scalar(
        select(LawVersion.id).where(LawVersion.law_id == law_id, LawVersion.effective_date == DAY)
    )


async def test_only_admin_can_enter(client):
    c, *_ = client
    assert (await c.get("/api/admin/posts")).status_code == 401
    assert (await c.get("/api/admin/posts", headers=_as("someone"))).status_code == 403
    assert (await c.get("/api/admin/posts", headers=_as("boss"))).status_code == 200


async def test_me_tells_whether_admin(client):
    c, *_ = client
    assert (await c.get("/api/auth/me", headers=_as("boss"))).json()["is_admin"] is True
    assert (await c.get("/api/auth/me", headers=_as("someone"))).json()["is_admin"] is False


async def test_list_shows_items_channels_and_default_caption(client):
    c, *_ = client
    body = (await c.get(f"/api/admin/posts?day={DAY}", headers=_as("boss"))).json()
    assert body["day"] == DAY.isoformat() and body["kind"] == "law"
    assert [ch["name"] for ch in body["channels"]] == ["telegram", "threads"]
    assert len(body["items"]) == 3
    item = next(i for i in body["items"] if i["law_id"] == LAW)
    assert item["law_type"] == "법률" and item["posted"] == {}
    assert item["kind"] == "law" and item["key"] == str(item["version_id"])
    assert item["bill_id"] is None and item["proposer"] is None
    assert item["impact"] is None  # 스텁 요약엔 영향도가 없다 — 키는 항상 있어야 한다
    assert item["image_url"] == "https://todaylaw.kr/api/capture?type=law&id=901766"
    assert "https://" not in item["caption"]  # 기본 문구엔 링크 줄이 없다
    assert item["caption"].endswith("#오늘의법 #법령 #시행 #자동차관리법")


async def test_publish_per_channel_with_custom_caption(client):
    c, telegram, threads, session = client
    vid = await _vid(session)

    first = await c.post(
        f"/api/admin/posts/{vid}/publish",
        headers=_as("boss"),
        json={"channels": ["threads"], "caption": "내가 고친 문구 <b>"},
    )
    assert first.status_code == 200
    body = first.json()
    assert body["status"] == "posted" and body["channels"] == {"threads": True}
    assert list(body["posted"]) == ["threads"]
    assert threads.sent[-1]["text"] == "내가 고친 문구 <b>"
    assert telegram.sent == [], "고른 채널에만 나간다"

    # 텔레그램은 나중에 따로 — 캡션은 HTML 이스케이프
    second = await c.post(
        f"/api/admin/posts/{vid}/publish",
        headers=_as("boss"),
        json={"channels": ["telegram", "threads"], "caption": "내가 고친 문구 <b>"},
    )
    body = second.json()
    assert body["status"] == "posted"
    assert body["channels"] == {"telegram": True} and body["already"] == ["threads"]
    assert sorted(body["posted"]) == ["telegram", "threads"]
    assert telegram.sent[-1]["caption"] == "내가 고친 문구 &lt;b&gt;"
    assert len(threads.sent) == 1, "이미 나간 채널엔 다시 안 올린다"

    third = await c.post(
        f"/api/admin/posts/{vid}/publish", headers=_as("boss"), json={"channels": ["telegram"]}
    )
    assert third.json()["status"] == "already_posted"

    version = await session.get(LawVersion, vid)
    await session.refresh(version)
    assert version.posted_at is not None and version.is_featured

    listed = (await c.get(f"/api/admin/posts?day={DAY}", headers=_as("boss"))).json()
    item = next(i for i in listed["items"] if i["law_id"] == LAW)
    assert sorted(item["posted"]) == ["telegram", "threads"]


async def test_failed_social_post_can_be_retried(client):
    c, telegram, threads, session = client
    vid = await _vid(session)
    threads.fail = True
    body = (
        await c.post(
            f"/api/admin/posts/{vid}/publish", headers=_as("boss"), json={"channels": ["threads"]}
        )
    ).json()
    assert body["status"] == "failed" and body["channels"] == {"threads": False}
    assert body["posted"] == {}
    rows = await session.scalar(select(SocialPost.id).where(SocialPost.version_id == vid))
    assert rows is None, "실패하면 선점을 풀어 다시 올릴 수 있어야 한다"

    threads.fail = False
    body = (
        await c.post(
            f"/api/admin/posts/{vid}/publish", headers=_as("boss"), json={"channels": ["threads"]}
        )
    ).json()
    assert body["status"] == "posted"


async def test_unknown_channel_and_missing_item(client):
    c, *_ = client
    res = await c.post("/api/admin/posts/1/publish", headers=_as("boss"), json={"channels": ["x"]})
    assert res.status_code == 422
    res = await c.post(
        "/api/admin/posts/999999999/publish", headers=_as("boss"), json={"channels": ["telegram"]}
    )
    assert res.status_code == 404


# --- 발의 의안 ------------------------------------------------------------------

def _propose_image(bill_id: str) -> str:
    return f"https://todaylaw.kr/api/capture?type=bill&id={bill_id}&stage=propose"


async def _bill_id(session) -> str:
    """픽스처 의안 중 DAY(2026-09-21) 에 발의된 것 하나."""
    await bill_sync(session, FixtureAssemblyClient(get_settings().fixtures_dir))
    return await session.scalar(
        select(Bill.bill_id).where(Bill.propose_date == DAY).order_by(Bill.bill_id).limit(1)
    )


async def test_bills_are_listed_by_propose_date_with_bill_caption(client):
    c, *_, session = client
    bill_id = await _bill_id(session)
    body = (await c.get(f"/api/admin/posts?day={DAY}&kind=bill", headers=_as("boss"))).json()
    assert body["kind"] == "bill" and body["items"]
    item = next(i for i in body["items"] if i["bill_id"] == bill_id)
    assert item["kind"] == "bill" and item["key"] == bill_id
    assert item["version_id"] is None and item["law_id"] is None and item["law_type"] is None
    assert item["effective_date"] == DAY.isoformat()  # 의안은 발의일
    assert item["proposer"] and item["posted"] == {}
    assert item["url"] == f"https://todaylaw.kr/bill/{bill_id}"
    assert item["image_url"] == _propose_image(bill_id) and item["extra_image_url"] is None
    assert item["vote_result"] is None and body["prev_day"] is None
    assert item["caption"].startswith("📝 9월 21일 발의")
    assert f"/bill/{bill_id}" not in item["caption"]
    # 대표발의 의원 · 발의자 정당이 해시태그로 붙는다 (픽스처: 홍길동 · 가나당 · 다라당)
    tags = "#오늘의법 #법안 #국회 #주택임대차보호법 #홍길동 #가나당 #다라당"
    assert item["caption"].endswith(tags)
    # 법령 목록에는 의안이 섞이지 않는다
    laws = (await c.get(f"/api/admin/posts?day={DAY}", headers=_as("boss"))).json()
    assert all(i["kind"] == "law" for i in laws["items"])


async def test_publish_bill_per_channel_and_history(client):
    c, telegram, threads, session = client
    bill_id = await _bill_id(session)

    first = await c.post(
        f"/api/admin/posts/{bill_id}/publish",
        headers=_as("boss"),
        json={"channels": ["telegram", "threads"]},
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["status"] == "posted" and body["channels"] == {"telegram": True, "threads": True}
    assert sorted(body["posted"]) == ["telegram", "threads"]
    sent = telegram.sent[-1]
    assert sent["photo"] == _propose_image(bill_id)
    assert sent["caption"].startswith("📝 9월 21일 발의")
    assert threads.sent[-1]["image_url"] == _propose_image(bill_id)

    rows = (
        await session.execute(select(SocialPost).where(SocialPost.bill_id == bill_id))
    ).scalars()
    assert sorted(r.channel for r in rows) == ["telegram", "threads"]
    assert all(r.version_id is None for r in rows)

    again = await c.post(
        f"/api/admin/posts/{bill_id}/publish", headers=_as("boss"), json={"channels": ["telegram"]}
    )
    assert again.json()["status"] == "already_posted"

    listed = (await c.get(f"/api/admin/posts?day={DAY}&kind=bill", headers=_as("boss"))).json()
    item = next(i for i in listed["items"] if i["bill_id"] == bill_id)
    assert sorted(item["posted"]) == ["telegram", "threads"]

    history = (await c.get("/api/admin/history", headers=_as("boss"))).json()
    assert {(r["kind"], r["key"]) for r in history} == {("bill", bill_id)}
    assert history[0]["url"] == f"https://todaylaw.kr/bill/{bill_id}"
    assert history[0]["effective_date"] == DAY.isoformat()


# --- 본회의 표결 ----------------------------------------------------------------

VOTED = "PRC_A2B6C0D1E2F3"  # 2026-09-25 수정가결 (찬성 3 · 반대 1 · 기권 1 · 불참 1)


async def _votes(session) -> None:
    assembly = FixtureAssemblyClient(get_settings().fixtures_dir)
    await bill_sync(session, assembly)
    await vote_sync(session, assembly)


async def test_vote_tab_opens_latest_vote_day_and_walks_between_days(client):
    c, *_, session = client
    empty = (await c.get("/api/admin/posts?kind=vote", headers=_as("boss"))).json()
    assert empty["items"] == [] and empty["prev_day"] is None  # 표결이 하나도 없어도 열린다

    await _votes(session)
    body = (await c.get("/api/admin/posts?kind=vote", headers=_as("boss"))).json()
    assert body["day"] == "2026-09-25" and body["next_day"] is None
    assert [i["key"] for i in body["items"]] == [f"vote:{VOTED}"]
    item = body["items"][0]
    assert item["kind"] == "vote" and item["effective_date"] == "2026-09-25"
    assert item["vote_result"] == "본회의 통과"
    assert item["vote_counts"] == "찬성 3 · 반대 1 · 기권 1 · 불참 1"
    assert item["caption"].startswith("🗳️ 9월 25일 본회의 통과\n찬성 3 · 반대 1")
    image = f"https://todaylaw.kr/api/capture?type=bill&id={VOTED}"
    assert (item["image_url"], item["extra_image_url"]) == (image, f"{image}&n=vote")

    older = (
        await c.get(f"/api/admin/posts?kind=vote&day={body['prev_day']}", headers=_as("boss"))
    ).json()
    assert older["day"] == "2026-03-12" and older["next_day"] == "2026-09-25"
    # 표결이 없는 날을 골라도 앞뒤 표결일은 알려 준다
    between = (await c.get("/api/admin/posts?kind=vote&day=2026-05-01", headers=_as("boss"))).json()
    assert between["items"] == []
    assert (between["prev_day"], between["next_day"]) == ("2026-03-12", "2026-09-25")


async def test_same_bill_posts_once_for_propose_and_once_for_vote(client):
    c, telegram, threads, session = client
    await _votes(session)
    proposed = await session.scalar(select(Bill.propose_date).where(Bill.bill_id == VOTED))

    async def post(key, **body):
        url = f"/api/admin/posts/{key}/publish"
        return (await c.post(url, headers=_as("boss"), json=body)).json()

    both = ["telegram", "threads"]
    assert (await post(VOTED, channels=both))["status"] == "posted"
    body = await post(f"vote:{VOTED}", channels=both)
    assert body["status"] == "posted" and sorted(body["posted"]) == both
    assert (await post(f"vote:{VOTED}", channels=both))["status"] == "already_posted"
    assert (await post(VOTED, channels=both))["status"] == "already_posted"

    # 발의는 한 장, 표결은 두 장 묶음
    assert [m["method"] for m in telegram.sent] == ["sendPhoto", "sendMediaGroup"]
    assert [m["kind"] for m in threads.sent] == ["image", "album"]
    assert telegram.sent[0]["caption"].startswith("📝")
    assert telegram.sent[1]["caption"].startswith("🗳️")
    assert telegram.sent[1]["photos"][1].endswith("&n=vote")

    history = (await c.get("/api/admin/history", headers=_as("boss"))).json()
    assert {(r["kind"], r["key"], r["effective_date"]) for r in history} == {
        ("bill", VOTED, proposed.isoformat()),
        ("vote", f"vote:{VOTED}", "2026-09-25"),
    }
    # 각 탭은 자기 소식의 게시 상태만 보여 준다
    bills = (
        await c.get(f"/api/admin/posts?kind=bill&day={proposed}", headers=_as("boss"))
    ).json()
    votes = (await c.get("/api/admin/posts?kind=vote", headers=_as("boss"))).json()
    assert sorted(next(i for i in bills["items"] if i["key"] == VOTED)["posted"]) == both
    assert sorted(votes["items"][0]["posted"]) == both


async def test_vote_post_can_send_only_the_first_image(client):
    c, telegram, threads, session = client
    await _votes(session)
    await c.post(
        f"/api/admin/posts/vote:{VOTED}/publish",
        headers=_as("boss"),
        json={"channels": ["telegram", "threads"], "album": False},
    )
    assert telegram.sent[-1]["method"] == "sendPhoto"
    assert threads.sent[-1]["kind"] == "image"


async def test_failed_vote_post_keeps_the_propose_record(client):
    """표결 게시가 실패해 선점을 풀 때 같은 법안의 발의 기록까지 지우면 안 된다."""
    c, telegram, threads, session = client
    await _votes(session)
    url = f"/api/admin/posts/{VOTED}/publish"
    await c.post(url, headers=_as("boss"), json={"channels": ["threads"]})
    threads.fail = True
    res = await c.post(
        f"/api/admin/posts/vote:{VOTED}/publish",
        headers=_as("boss"),
        json={"channels": ["threads"]},
    )
    assert res.json()["status"] == "failed" and res.json()["posted"] == {}
    rows = (await session.scalars(select(SocialPost).where(SocialPost.bill_id == VOTED))).all()
    assert [(r.is_vote, r.pending) for r in rows] == [(False, False)]


async def test_interrupted_post_needs_check_then_retry_or_done(client):
    """선점만 되고 끊긴 채널 — ✓ 로 보이지 않고, 오래되면 확인 필요로 바뀌어 정리할 수 있다."""
    c, telegram, threads, session = client
    bill_id = await _bill_id(session)
    publish_url = f"/api/admin/posts/{bill_id}/publish"
    resolve_url = f"/api/admin/posts/{bill_id}/resolve"

    async def state():
        res = await c.get(f"/api/admin/posts?day={DAY}&kind=bill", headers=_as("boss"))
        item = next(i for i in res.json()["items"] if i["key"] == bill_id)
        return item["posted"], item["pending"]

    async def post(url, **body):
        return await c.post(url, headers=_as("boss"), json=body)

    session.add(SocialPost(bill_id=bill_id, channel="threads", pending=True))
    await session.commit()
    assert await state() == ({}, {"threads": False})  # 방금 시작 — 올리는 중
    assert (await post(publish_url, channels=["threads"])).json()["status"] == "already_posted"
    assert (await post(resolve_url, channel="threads", outcome="retry")).status_code == 409
    history = (await c.get("/api/admin/history", headers=_as("boss"))).json()
    assert history == []

    await session.execute(
        update(SocialPost).values(posted_at=datetime.now(UTC) - timedelta(minutes=10))
    )
    await session.commit()
    assert await state() == ({}, {"threads": True})  # 확인 필요
    assert (await post(publish_url, channels=["threads"])).json()["status"] == "already_posted"
    assert threads.sent == []  # 확인 전에는 다시 올리지 않는다

    res = await post(resolve_url, channel="threads", outcome="retry")
    assert res.json() == {"posted": {}, "pending": {}}
    body = (await post(publish_url, channels=["threads"])).json()
    assert body["status"] == "posted" and body["pending"] == {} and len(threads.sent) == 1
    # 정상으로 나간 건은 정리 대상이 아니다
    assert (await post(resolve_url, channel="threads", outcome="retry")).status_code == 409

    session.add(
        SocialPost(
            bill_id=bill_id,
            channel="telegram",
            pending=True,
            posted_at=datetime.now(UTC) - timedelta(minutes=10),
        )
    )
    await session.commit()
    body = (await post(resolve_url, channel="telegram", outcome="posted")).json()
    assert set(body["posted"]) == {"threads", "telegram"} and body["pending"] == {}
    assert telegram.sent == []


async def test_failed_bill_post_releases_claim(client):
    c, telegram, threads, session = client
    bill_id = await _bill_id(session)
    threads.fail = True
    body = (
        await c.post(
            f"/api/admin/posts/{bill_id}/publish",
            headers=_as("boss"),
            json={"channels": ["threads"]},
        )
    ).json()
    assert body["status"] == "failed" and body["posted"] == {}
    claimed = await session.scalar(select(SocialPost.id).where(SocialPost.bill_id == bill_id))
    assert claimed is None
    res = await c.post(
        "/api/admin/posts/PRC_NOPE/publish", headers=_as("boss"), json={"channels": ["telegram"]}
    )
    assert res.status_code == 404


async def test_auto_post_goes_to_telegram_only_by_default(synced, monkeypatch):
    """SNS 는 관리자 페이지에서 골라 올리는 게 기본 — 아침 자동 게시는 텔레그램만."""
    settings = get_settings()
    monkeypatch.setattr(settings, "site_url", "https://todaylaw.kr")
    monkeypatch.setattr(settings, "auto_post_mode", "all")
    monkeypatch.setattr(settings, "auto_post_interval", 0)
    monkeypatch.setattr(settings, "telegram_admin_chat_id", 4242)
    telegram = StubTelegram()
    threads = StubSocial("threads")
    result = await telegram_digest(synced, telegram, settings, DAY, social=[threads])
    assert len([m for m in telegram.sent if m["method"] == "sendPhoto"]) == 3
    assert [m["kind"] for m in threads.sent] == ["text"], "아침 요약 글만, 카드는 안 올린다"
    assert "자동 게시 3건 (대상 3/3건)" in result.notes
    # 자동으로 나간 텔레그램도 채널별 기록에 남아 관리자 페이지에 ✅ 로 보인다
    channels = (await synced.execute(select(SocialPost.channel))).scalars().all()
    assert channels == ["telegram"] * 3


async def test_load_posters_is_patchable(session):
    """픽스처가 load_posters 를 바꿔치기하므로 실제 함수도 계약을 지키는지 한 번 확인."""
    await save_token(session, "threads", "u1", "t1", None)
    assert [p.name for p in await load_posters(session)] == ["threads"]


# --- 운영 현황 · 이력 · SNS · 설정 -------------------------------------------------

async def test_overview_shows_runs_today_and_failures(client):
    c, telegram, threads, session = client
    vid = await _vid(session)
    await c.post(
        f"/api/admin/posts/{vid}/publish", headers=_as("boss"), json={"channels": ["telegram"]}
    )
    body = (await c.get("/api/admin/overview", headers=_as("boss"))).json()
    assert body["env"]["data_source"] == "fixture"
    assert {r["job_name"] for r in body["latest"]} >= {"law_sync"}
    law_sync = next(r for r in body["latest"] if r["job_name"] == "law_sync")
    assert law_sync["label"] == "법령 수집" and law_sync["status"] == "success"
    assert law_sync["upserted"] > 0
    assert body["failures_unresolved"] == 0 and body["failures"] == []
    assert body["db_size_limit_mb"] == get_settings().db_size_limit_mb
    assert "today" in body and "posted" in body["today"]


async def test_history_lists_posts_newest_first_with_channel_filter(client):
    c, telegram, threads, session = client
    vid = await _vid(session)
    await c.post(
        f"/api/admin/posts/{vid}/publish",
        headers=_as("boss"),
        json={"channels": ["telegram", "threads"]},
    )
    rows = (await c.get("/api/admin/history", headers=_as("boss"))).json()
    assert sorted(r["channel"] for r in rows) == ["telegram", "threads"]
    assert rows[0]["law_id"] == LAW and rows[0]["url"] == "https://todaylaw.kr/law/901766"
    assert rows[0]["kind"] == "law" and rows[0]["key"] == str(vid) and rows[0]["bill_id"] is None
    only = (await c.get("/api/admin/history?channel=threads", headers=_as("boss"))).json()
    assert [r["channel"] for r in only] == ["threads"]


async def test_social_status_and_disconnect(client):
    c, *_, session = client
    await save_token(session, "threads", "u1", "t1", None)
    rows = (await c.get("/api/admin/social", headers=_as("boss"))).json()
    assert [(r["provider"], r["connected"]) for r in rows] == [
        ("threads", True), ("instagram", False),
    ]
    assert rows[0]["label"] == "스레드" and rows[0]["user_id"] == "u1"
    assert (await c.delete("/api/admin/social/threads", headers=_as("boss"))).status_code == 204
    rows = (await c.get("/api/admin/social", headers=_as("boss"))).json()
    assert rows[0]["connected"] is False
    assert (await c.delete("/api/admin/social/x", headers=_as("boss"))).status_code == 404


async def test_settings_override_env_and_batch_reads_them(client):
    c, *_, session = client
    settings = get_settings()
    items = (await c.get("/api/admin/settings", headers=_as("boss"))).json()
    mode = next(i for i in items if i["key"] == "auto_post_mode")
    assert mode["value"] == settings.auto_post_mode and mode["overridden"] is False
    assert mode["options"] == ["all", "laws", "off"]

    res = await c.put(
        "/api/admin/settings",
        headers=_as("boss"),
        json={"values": {"auto_post_mode": "laws", "auto_post_channels": "telegram, threads"}},
    )
    assert res.status_code == 200
    by_key = {i["key"]: i for i in res.json()}
    assert by_key["auto_post_mode"]["value"] == "laws" and by_key["auto_post_mode"]["overridden"]
    assert by_key["auto_post_channels"]["value"] == "telegram,threads"

    # 배치가 기동 때 적용한다
    from app.runtime_settings import apply_overrides

    before = settings.auto_post_mode
    try:
        notes = await apply_overrides(session, settings)
        assert settings.auto_post_mode == "laws"
        assert settings.auto_post_channel_list == ["telegram", "threads"]
        assert any("아침 자동 게시: laws" in n for n in notes)
    finally:
        settings.auto_post_mode = before
        settings.auto_post_channels = "telegram"

    # 잘못된 값은 거부, None 은 env 로 되돌림
    bad = await c.put(
        "/api/admin/settings", headers=_as("boss"), json={"values": {"auto_post_mode": "x"}}
    )
    assert bad.status_code == 422
    bad = await c.put(
        "/api/admin/settings", headers=_as("boss"), json={"values": {"jwt_secret": "x"}}
    )
    assert bad.status_code == 422
    res = await c.put(
        "/api/admin/settings",
        headers=_as("boss"),
        json={"values": {"auto_post_mode": None, "auto_post_channels": None}},
    )
    by_key = {i["key"]: i for i in res.json()}
    assert by_key["auto_post_mode"]["overridden"] is False


async def test_queue_keeps_edited_caption_and_clears_after_posting(client):
    c, telegram, threads, session = client
    vid = await _vid(session)
    url = f"/api/admin/queue/{vid}"
    saved = await c.put(
        url,
        headers=_as("boss"),
        json={"channels": ["telegram", "threads"], "caption": "💡 오늘부터 시행\n\n고친 글"},
    )
    assert saved.status_code == 200
    # 오늘이 시행일이 아니므로 첫 줄은 날짜로 바뀌어 보인다
    caption = saved.json()["queued"]["caption"]
    assert "9월 21일부터 시행\n\n고친 글" in caption and "오늘" not in caption

    body = (await c.get("/api/admin/queue", headers=_as("boss"))).json()
    assert [i["key"] for i in body["items"]] == [str(vid)]
    listed = (await c.get(f"/api/admin/posts?day={DAY}", headers=_as("boss"))).json()
    assert {i["key"] for i in listed["items"] if i["queued"]} == {str(vid)}

    publish = f"/api/admin/posts/{vid}/publish"
    sent = {"caption": "💡 오늘부터 시행\n\n고친 글"}
    await c.post(publish, headers=_as("boss"), json={**sent, "channels": ["telegram"]})
    assert telegram.sent[-1]["caption"] == caption
    body = (await c.get("/api/admin/queue", headers=_as("boss"))).json()
    assert body["items"][0]["queued"]["channels"] == ["threads"], "올라간 채널만 빠진다"

    await c.post(publish, headers=_as("boss"), json={**sent, "channels": ["threads"]})
    assert threads.sent[-1]["text"] == caption
    assert (await c.get("/api/admin/queue", headers=_as("boss"))).json()["items"] == []


async def test_queue_keeps_order_on_edit_and_can_remove(client):
    c, *_ = client
    listed = (await c.get(f"/api/admin/posts?day={DAY}", headers=_as("boss"))).json()
    keys = [i["key"] for i in listed["items"]][::-1]
    for key in [*keys, keys[0]]:  # 첫 건을 다시 저장해도 순서는 그대로
        r = await c.put(
            f"/api/admin/queue/{key}", headers=_as("boss"), json={"channels": ["telegram"]}
        )
        assert r.status_code == 200
    body = (await c.get("/api/admin/queue", headers=_as("boss"))).json()
    assert [i["key"] for i in body["items"]] == keys
    assert body["items"][0]["queued"]["caption"] is None

    assert (await c.delete(f"/api/admin/queue/{keys[0]}", headers=_as("boss"))).status_code == 204
    body = (await c.get("/api/admin/queue", headers=_as("boss"))).json()
    assert [i["key"] for i in body["items"]] == keys[1:]


async def test_queue_rejects_unknown_target_channel_and_user(client):
    c, _, _, session = client
    vid = await _vid(session)
    ok = {"channels": ["telegram"]}
    assert (await c.put("/api/admin/queue/999999", headers=_as("boss"), json=ok)).status_code == 404
    bad = {"channels": ["myspace"]}
    r = await c.put(f"/api/admin/queue/{vid}", headers=_as("boss"), json=bad)
    assert r.status_code == 422
    assert (await c.get("/api/admin/queue", headers=_as("someone"))).status_code == 403
