"""SNS 자동 게시(.docs/12) — 스레드·인스타 Graph API 는 MockTransport 로 흉내 낸다."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs

import httpx
import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.ingest.fixture import FixtureLawClient
from app.ingest.jobs import law_sync
from app.models import LawVersion, SocialToken
from app.notify import social as social_module
from app.notify.digest import pick_auto, publish, telegram_digest
from app.notify.social import (
    SPECS,
    MetaPoster,
    StubSocial,
    clip,
    load_posters,
    refresh_expiring_tokens,
    save_token,
)
from app.notify.telegram import (
    LiveTelegram,
    PostItem,
    StubTelegram,
    VoteNews,
    digest_social_text,
    item_capture_url,
    item_images,
    law_name_tag,
    post_caption,
    refresh_head,
    social_caption,
)
from app.tools.social_auth import authorize_url, code_from_redirect

DAY = date(2026, 9, 21)
SITE = "https://todaylaw.kr"


@pytest.fixture
def settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "telegram_admin_chat_id", 4242)
    monkeypatch.setattr(s, "site_url", SITE)
    monkeypatch.setattr(s, "auto_post_mode", "off")
    monkeypatch.setattr(s, "auto_post_interval", 0)
    return s


@pytest.fixture
async def synced(session, fixtures_dir):
    await law_sync(session, FixtureLawClient(fixtures_dir), ["20260901~20260930"])
    return session


def _item(**kw) -> PostItem:
    base = dict(
        version_id=1, law_id="000001", official_name="자동차관리법", law_type="법률",
        dept_name="국토교통부", effective_date=DAY, easy_name="자동차 검사 주기 연장",
        one_liner="신차 첫 검사가 4년 뒤로 늦춰집니다",
    )
    return PostItem(**{**base, **kw})


# --- 문구 ------------------------------------------------------------------------

def test_bill_caption_says_proposed_and_links_bill():
    item = _item(
        kind="bill", bill_id="PRC_1", version_id=None, law_id=None, law_type=None,
        dept_name=None, official_name="주택임대차보호법 일부개정법률안",
        proposer="홍길동 의원 외 9인", committee=None,
        members=("홍길동",), parties=("더불어민주당", "국민의 힘"),
    )
    assert item.key == "PRC_1"
    text = social_caption(item, DAY, SITE)
    assert text.startswith("📝 9월 21일 발의\n\n자동차 검사 주기 연장")
    assert "주택임대차보호법 일부개정법률안 · 홍길동 의원 외 9인" in text
    assert "PRC_1" not in text and "자세히" not in text  # 링크 줄 없음
    # 대표발의 의원 · 정당(공백은 빼서 한 태그로)
    assert text.endswith("#오늘의법 #법안 #국회 #주택임대차보호법 #홍길동 #더불어민주당 #국민의힘")
    image = item_capture_url(SITE, item, "jpg")
    assert image == f"{SITE}/api/capture?type=bill&id=PRC_1&format=jpg&stage=propose"

def _vote(**kw) -> VoteNews:
    base = dict(
        first_date=date(2026, 12, 2), yes=174, no=84, abstain=7, absent=34,
        passed=True, has_parties=True,
    )
    return VoteNews(**{**base, **kw})


def _vote_item(vote: VoteNews, **kw) -> PostItem:
    return _item(
        **{
            **dict(
                kind="vote", bill_id="PRC_1", version_id=None, law_id=None, law_type=None,
                dept_name=None, official_name="관세법 일부개정법률안(대안)", vote=vote,
                proposer="재정경제기획위원장", effective_date=date(2026, 12, 2),
            ),
            **kw,
        }
    )


def test_vote_caption_starts_with_result_and_counts():
    item = _vote_item(_vote(promulgated=True, starts=date(2027, 1, 1)))
    assert item.key == "vote:PRC_1"
    text = social_caption(item, DAY, SITE)
    assert text.startswith(
        "🗳️ 12월 2일 본회의 통과\n찬성 174 · 반대 84 · 기권 7 · 불참 34\n\n자동차 검사 주기 연장"
    )
    assert "2027년 1월 1일부터 시행" in text and "고쳐" not in text and "공포 전" not in text
    assert "#본회의" in text and "발의" not in text
    html_text = post_caption(item, DAY, SITE)
    assert "<b>자동차 검사 주기 연장</b>" in html_text and f"{SITE}/bill/PRC_1" in html_text
    # 두 장 — 요약 카드와 정당별 표결. 인스타는 둘 다 jpg
    first = f"{SITE}/api/capture?type=bill&id=PRC_1"
    assert item_images(SITE, item) == [first, f"{first}&n=vote"]
    assert item_images(SITE, item, "jpg") == [f"{first}&format=jpg", f"{first}&format=jpg&n=vote"]


def test_vote_caption_tells_amended_and_not_yet_promulgated():
    text = social_caption(_vote_item(_vote(amended=True)), DAY, SITE)
    assert "국회에서 내용을 고쳐 통과했어요. 위 요약은 발의 때 내용이에요." in text
    assert "아직 공포 전이에요" in text
    # 요약이 없으면 요약 이야기를 하지 않는다 · 정당별 집계가 없으면 그림은 한 장
    item = _vote_item(_vote(amended=True, has_parties=False), one_liner=None)
    assert "위 요약" not in social_caption(item, DAY, SITE)
    assert len(item_images(SITE, item)) == 1


def test_vote_caption_of_failed_revote_does_not_read_as_passed():
    vote = _vote(passed=False, revoted=True, first_date=date(2026, 7, 4), yes=189, no=1)
    text = social_caption(_vote_item(vote, effective_date=date(2026, 7, 25)), DAY, SITE)
    assert text.startswith("🗳️ 7월 25일 재표결 부결\n첫 표결(7월 4일) 찬성 189 · 반대 1")
    assert "통과" not in text and "시행" not in text and "공포" not in text


async def test_telegram_album_puts_caption_on_first_photo_only(monkeypatch):
    live = LiveTelegram("t")
    sent = {}

    async def _call(method, payload, timeout=15.0):
        sent.update(method=method, payload=payload)
        return {"ok": True, "result": [{"message_id": 7}, {"message_id": 8}]}

    monkeypatch.setattr(live, "_call", _call)
    await live.send_album("@c", ["https://a", "https://b"], "글")
    assert sent["method"] == "sendMediaGroup"
    first, second = sent["payload"]["media"]
    assert first["caption"] == "글" and first["parse_mode"] == "HTML" and "caption" not in second


def test_social_caption_is_plain_text_with_link_and_tags():
    text = social_caption(_item(), DAY, SITE)
    assert text.startswith("💡 오늘(9월 21일)부터 시행\n")
    assert "자동차 검사 주기 연장" in text and "자동차관리법 · 국토교통부" in text
    assert SITE not in text and "<b>" not in text
    assert text.endswith("#오늘의법 #법령 #시행 #자동차관리법")


def test_social_caption_links_that_days_version_when_not_current():
    text = social_caption(_item(is_current=False), date(2026, 9, 1), SITE)
    assert text.startswith("💡 9월 21일부터 시행\n")


def test_law_head_adds_year_when_it_differs():
    text = social_caption(_item(), date(2027, 1, 2), SITE)
    assert text.startswith("💡 2026년 9월 21일부터 시행\n")


def test_refresh_head_follows_the_posting_day():
    later = date(2026, 9, 23)
    new = "💡 9월 21일부터 시행\n\n고친 글"
    for head in ("💡 오늘부터 시행", "💡 오늘(9월 21일)부터 시행", "💡 9월 21일 시행"):
        assert refresh_head(f"{head}\n\n고친 글", _item(), later) == new
    assert refresh_head(new, _item(), DAY).startswith("💡 오늘(9월 21일)부터 시행\n")
    mine = "오늘부터 꼭 알아 두세요\n💡 오늘부터 시행"
    assert refresh_head(mine, _item(), later) == mine, "직접 쓴 첫 줄은 그대로"


def test_digest_social_text_caps_at_five_and_links_day_page():
    items = [_item(version_id=i, official_name=f"법{i}", easy_name=None) for i in range(8)]
    text = digest_social_text(DAY, items, SITE)
    assert "법률 8건 · 전체 8건" in text
    assert "5. 법4" in text and "6. 법5" not in text
    assert f"{SITE}/date/2026-09-21" in text
    assert len(text) <= 500


def test_clip_keeps_link_line():
    text = "가" * 600 + "\n자세히 → https://x/y"
    out = clip(text, 500)
    assert len(out) <= 500 and out.endswith("https://x/y") and "…" in out


# --- Graph API 흐름 -----------------------------------------------------------------

class Graph:
    """컨테이너 생성 → 상태 조회(IN_PROGRESS 한 번) → 게시 를 흉내 내는 가짜 서버."""

    def __init__(self, *, fail_at: str | None = None, status_field: str = "status") -> None:
        self.calls: list[tuple[str, str, dict]] = []
        self.fail_at = fail_at
        self.status_field = status_field
        self.polls = 0
        self.items = 0
        self.ig_accounts = [{"id": "17841400", "username": "todaylaw"}]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET":
            params = dict(request.url.params)
        else:
            params = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        self.calls.append((request.method, path, params))
        assert params.get("access_token") == "tok"
        if path.endswith("/threads") or path.endswith("/media"):
            if self.fail_at and self.fail_at in ("create", params.get("image_url")):
                return httpx.Response(400, json={"error": {"message": "bad image"}})
            if "is_carousel_item" in params:
                self.items += 1
                return httpx.Response(200, json={"id": f"item{self.items}"})
            return httpx.Response(200, json={"id": "c1"})
        if "/item" in path:
            return httpx.Response(200, json={self.status_field: "FINISHED"})
        if path.endswith("/c1"):
            self.polls += 1
            if self.polls == 1:
                state = "IN_PROGRESS"
            else:
                state = "ERROR" if self.fail_at == "status" else "FINISHED"
            return httpx.Response(200, json={"id": "c1", self.status_field: state})
        if path.endswith("_publish"):
            assert params["creation_id"] == "c1"
            if self.fail_at == "publish":
                return httpx.Response(500, json={"error": {"message": "boom"}})
            return httpx.Response(200, json={"id": "post9"})
        if path.endswith("/me/assigned_instagram_accounts"):
            # Unified login 토큰 — 구성에서 고른 인스타 계정 목록
            assert "graph.facebook.com" in str(request.url)
            return httpx.Response(200, json={"data": self.ig_accounts})
        if path.endswith("/me"):
            # 실제 Threads API 처럼 없는 필드(user_id)를 달라고 하면 통째로 거부한다
            if "threads.net" in str(request.url) and "user_id" in params.get("fields", ""):
                error = {"message": "nonexisting field (user_id)"}
                return httpx.Response(400, json={"error": error})
            me = {"id": "17841", "user_id": "9001", "username": "todaylaw"}
            wanted = params.get("fields", "").split(",")
            return httpx.Response(200, json={k: v for k, v in me.items() if k in wanted})
        if path.endswith("/refresh_access_token"):
            return httpx.Response(200, json={"access_token": "tok2", "expires_in": 5184000})
        return httpx.Response(404, json={"error": {"message": path}})


@pytest.fixture
def graph(monkeypatch):
    server = Graph()
    monkeypatch.setattr(
        social_module,
        "http_client_factory",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(server)),
    )
    monkeypatch.setattr(MetaPoster, "poll_interval", 0)
    return server


def _poster(name: str) -> MetaPoster:
    return MetaPoster(SPECS[name], "9001", "tok")


async def test_threads_image_post_walks_create_wait_publish(graph):
    post_id = await _poster("threads").post_image("https://todaylaw.kr/api/capture?x", "본문")
    assert post_id == "post9"
    methods = [(m, p.rsplit("/", 1)[-1]) for m, p, _ in graph.calls]
    assert methods == [
        ("POST", "threads"), ("GET", "c1"), ("GET", "c1"), ("POST", "threads_publish"),
    ]
    create = graph.calls[0][2]
    assert create["media_type"] == "IMAGE" and "image_url" in create and create["text"] == "본문"


@pytest.mark.parametrize(("name", "text_field"), [("threads", "text"), ("instagram", "caption")])
async def test_album_builds_items_then_one_carousel(graph, name, text_field):
    graph.status_field = SPECS[name].status_field
    assert await _poster(name).post_album(["https://a", "https://b"], "본문") == "post9"
    posts = [params for method, _, params in graph.calls if method == "POST"]
    first, second, carousel, publish_call = posts
    assert (first["image_url"], second["image_url"]) == ("https://a", "https://b")
    assert first["is_carousel_item"] == second["is_carousel_item"] == "true"
    assert "본문" not in first.values()  # 글은 묶음에만 단다
    # 인스타는 낱장에 media_type 을 받지 않는다
    assert first.get("media_type") == ("IMAGE" if name == "threads" else None)
    assert carousel["media_type"] == "CAROUSEL" and carousel["children"] == "item1,item2"
    assert carousel[text_field] == "본문" and publish_call["creation_id"] == "c1"


async def test_album_with_a_bad_image_is_not_published(graph):
    graph.fail_at = "https://b"
    assert await _poster("threads").post_album(["https://a", "https://b"], "본문") is None
    assert not [p for _, p, _ in graph.calls if p.endswith("_publish")]


async def test_threads_text_post_carries_link_attachment(graph):
    assert await _poster("threads").post_text("요약", link="https://todaylaw.kr/date/2026-09-21")
    create = graph.calls[0][2]
    assert create["media_type"] == "TEXT" and "link_attachment" in create


async def test_instagram_uses_caption_and_status_code(graph, monkeypatch):
    graph.status_field = "status_code"
    poster = _poster("instagram")
    assert await poster.post_image("https://todaylaw.kr/api/capture?format=jpg", "캡션") == "post9"
    create = graph.calls[0][2]
    assert create["caption"] == "캡션" and "media_type" not in create
    assert graph.calls[1][2]["fields"] == "status_code"
    # 인스타는 글만 올리는 건 없다
    assert await poster.post_text("x") is None and len(graph.calls) == 4


@pytest.mark.parametrize("stage", ["create", "status", "publish"])
async def test_failures_return_none_without_raising(graph, stage):
    graph.fail_at = stage
    assert await _poster("threads").post_image("https://i", "t") is None


async def test_whoami_instagram_reads_assigned_account(graph):
    assert await _poster("instagram").whoami() == "17841400"
    assert graph.calls[0][1] == "/v23.0/me/assigned_instagram_accounts"


async def test_whoami_instagram_without_granted_account_is_none(graph):
    # 로그인 때 자산 화면에서 인스타 계정을 안 고르면 목록이 비어 온다
    graph.ig_accounts = []
    assert await _poster("instagram").whoami() is None


async def test_instagram_posts_on_facebook_graph(graph):
    graph.status_field = "status_code"
    assert await _poster("instagram").post_image("https://i?format=jpg", "캡션") == "post9"
    assert graph.calls[0][1] == "/v23.0/9001/media"


async def test_whoami_threads_asks_only_threads_fields(graph):
    # 2026-11-24 실제 연결에서 user_id 를 같이 요청해 계정 확인이 실패했다
    assert await _poster("threads").whoami() == "17841"


# --- 토큰 저장소 --------------------------------------------------------------------

async def test_load_posters_only_for_saved_providers(session):
    assert await load_posters(session) == []
    await save_token(session, "threads", "9001", "tok", None)
    posters = await load_posters(session)
    assert [p.name for p in posters] == ["threads"]
    assert posters[0].image_format is None and SPECS["instagram"].image_format == "jpg"


async def test_refresh_only_when_expiring(session, graph):
    now = datetime.now(UTC)
    await save_token(session, "threads", "9001", "tok", now + timedelta(days=50))
    await save_token(session, "instagram", "9001", "tok", None)
    # 스레드는 만료가 아직 멀고 인스타는 만료가 없다
    assert await refresh_expiring_tokens(session, now) == []

    await save_token(session, "threads", "9001", "tok", now + timedelta(days=5))
    notes = await refresh_expiring_tokens(session, now)
    assert notes == [f"스레드 토큰 갱신 → {(now + timedelta(days=60)):%Y-%m-%d} 까지"]
    rows = {r.provider: r for r in (await session.execute(select(SocialToken))).scalars()}
    assert rows["threads"].access_token == "tok2" and rows["instagram"].access_token == "tok"
    assert rows["instagram"].expires_at is None


async def test_refresh_failure_is_noted_not_raised(session, graph, monkeypatch):
    def refuse(request):
        return httpx.Response(400, json={"error": {"message": "too fresh"}})

    monkeypatch.setattr(
        social_module, "http_client_factory",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(refuse)),
    )
    await save_token(session, "threads", "9001", "tok", None)
    notes = await refresh_expiring_tokens(session)
    assert "스레드 토큰 갱신 실패" in notes[0]


# --- 발송 흐름에 붙기 --------------------------------------------------------------

async def test_digest_posts_short_summary_to_text_channels_only(synced, settings):
    telegram = StubTelegram()
    threads = StubSocial("threads")
    instagram = StubSocial("instagram", text_posts=False, image_format="jpg")
    result = await telegram_digest(synced, telegram, settings, DAY, social=[threads, instagram])
    assert result.upserted == 2
    assert len(threads.sent) == 1 and threads.sent[0]["kind"] == "text"
    assert threads.sent[0]["link"] == f"{SITE}/date/2026-09-21"
    assert instagram.sent == []
    assert "스레드 아침 요약 게시" in result.notes


async def test_digest_manual_only_posts_nothing_but_admin_dm(synced, settings, monkeypatch):
    # 요약 글도 자동 게시도 끄면 채널·SNS 엔 아무것도 안 나가고 관리자 선별 DM 만 온다
    monkeypatch.setattr(settings, "morning_summary", "off")
    telegram = StubTelegram()
    threads = StubSocial("threads")
    result = await telegram_digest(synced, telegram, settings, DAY, social=[threads])
    assert threads.sent == []
    assert [m["chat_id"] for m in telegram.sent] == [settings.telegram_admin_chat_id]
    assert "아침 요약 글 끔 → 채널·SNS 엔 고른 것만" in result.notes


async def test_publish_posts_image_to_every_channel_with_right_format(synced, settings):
    telegram = StubTelegram()
    threads = StubSocial("threads")
    instagram = StubSocial("instagram", text_posts=False, image_format="jpg")
    version_id = await synced.scalar(
        select(LawVersion.id).where(LawVersion.law_id == "901766", LawVersion.effective_date == DAY)
    )
    result = await publish(synced, telegram, settings, version_id, social=[threads, instagram])
    assert result.status == "posted" and result.social == {"threads": True, "instagram": True}
    assert threads.sent[0]["image_url"].endswith("/api/capture?type=law&id=901766")
    assert instagram.sent[0]["image_url"].endswith("/api/capture?type=law&id=901766&format=jpg")
    assert "<b>" not in instagram.sent[0]["text"]
    assert result.answer("채널에 발송했습니다") == "채널에 발송했습니다 · 스레드 ✅ · 인스타 ✅"


async def test_publish_skips_social_when_telegram_fails(synced, settings):
    telegram = StubTelegram(fail=True)
    threads = StubSocial("threads")
    version_id = await synced.scalar(
        select(LawVersion.id).where(LawVersion.law_id == "901766", LawVersion.effective_date == DAY)
    )
    result = await publish(synced, telegram, settings, version_id, social=[threads])
    assert result.status == "failed" and threads.sent == []


async def test_publish_reports_social_failure_per_channel(synced, settings):
    telegram = StubTelegram()
    version_id = await synced.scalar(
        select(LawVersion.id).where(LawVersion.law_id == "901766", LawVersion.effective_date == DAY)
    )
    result = await publish(
        synced, telegram, settings, version_id,
        social=[StubSocial("threads", fail=True), StubSocial("instagram", text_posts=False)],
    )
    assert result.status == "posted" and result.social == {"threads": False, "instagram": True}
    assert result.answer("ok") == "ok · 스레드 ❌ · 인스타 ✅"


# --- 발급 도구 ----------------------------------------------------------------------

def test_authorize_url_and_code_parsing():
    url = authorize_url("threads", "app1", "https://todaylaw.site/")
    assert url.startswith("https://threads.net/oauth/authorize?")
    assert "threads_content_publish" in url
    url = authorize_url("instagram", "meta1", "https://todaylaw.site/", "1691")
    assert url.startswith("https://www.facebook.com/v23.0/dialog/oauth?")
    query = parse_qs(url.split("?", 1)[1])
    assert query["config_id"] == ["1691"] and query["client_id"] == ["meta1"]
    assert "scope" not in query and query["redirect_uri"] == ["https://todaylaw.site/"]
    assert code_from_redirect("https://todaylaw.site/?code=AQBx#_") == "AQBx"
    assert code_from_redirect("  AQBx#_ ") == "AQBx"
    assert code_from_redirect("https://todaylaw.site/?error=denied") is None


# --- 전건 자동 게시 ----------------------------------------------------------------

def test_pick_auto_laws_first_then_cap():
    items = [_item(version_id=i, law_type="대통령령") for i in range(3)]
    items += [_item(version_id=10 + i, law_type="법률") for i in range(2)]
    assert [i.version_id for i in pick_auto(items, "all", 4)] == [10, 11, 0, 1]
    assert [i.version_id for i in pick_auto(items, "laws", 4)] == [10, 11]


async def test_auto_post_sends_every_item_separately(synced, settings, monkeypatch):
    monkeypatch.setattr(settings, "auto_post_mode", "all")
    monkeypatch.setattr(settings, "auto_post_channels", "telegram,threads")
    telegram = StubTelegram()
    threads = StubSocial("threads")
    result = await telegram_digest(synced, telegram, settings, DAY, social=[threads])
    photos = [m for m in telegram.sent if m["method"] == "sendPhoto"]
    assert len(photos) == 3  # 픽스처: 그날 시행 3건 전부 한 건씩
    assert len({m["photo"] for m in photos}) == 3
    # 스레드: 아침 요약 글 1 + 카드 이미지 3
    assert [m["kind"] for m in threads.sent] == ["text", "image", "image", "image"]
    assert "자동 게시 3건 (대상 3/3건) · 스레드 3건" in result.notes
    # 전부 나갔으니 관리자 선별 DM 은 없다
    assert not any("reply_markup" in m and m["reply_markup"] for m in telegram.sent)
    assert await synced.scalar(
        select(func.count()).select_from(LawVersion).where(
            LawVersion.effective_date == DAY, LawVersion.posted_at.is_(None)
        )
    ) == 0


async def test_auto_post_laws_mode_leaves_rest_for_admin(synced, settings, monkeypatch):
    monkeypatch.setattr(settings, "auto_post_mode", "laws")
    telegram = StubTelegram()
    await telegram_digest(synced, telegram, settings, DAY, social=[])
    photos = [m for m in telegram.sent if m["method"] == "sendPhoto"]
    assert len(photos) == 1  # 법률 1건만 자동
    admin = [m for m in telegram.sent if m.get("reply_markup")]
    assert len(admin) == 1 and len(admin[0]["reply_markup"]["inline_keyboard"]) == 2


async def test_auto_post_is_idempotent_on_rerun(synced, settings, monkeypatch):
    monkeypatch.setattr(settings, "auto_post_mode", "all")
    telegram = StubTelegram()
    await telegram_digest(synced, telegram, settings, DAY, social=[])
    first = len(telegram.sent)
    await telegram_digest(synced, telegram, settings, DAY, social=[])
    # 두 번째 실행: 요약 1건만 다시 나가고 카드는 다시 안 나간다 (posted_at 선점)
    assert len(telegram.sent) == first + 1


def test_caption_adds_ai_keywords_after_law_name():
    text = social_caption(_item(keywords=("자동차검사", "신차")), DAY, SITE)
    assert text.endswith("#오늘의법 #법령 #시행 #자동차관리법 #자동차검사 #신차")


@pytest.mark.parametrize(
    ("name", "tag"),
    [
        ("고등교육법 일부개정법률안(대안)", "#고등교육법"),
        ("고등교육법 시행령", "#고등교육법"),
        ("자동차관리법 시행규칙", "#자동차관리법"),
        ("조세특례제한법", "#조세특례제한법"),
    ],
)
def test_law_name_tag(name, tag):
    assert law_name_tag(name) == tag
