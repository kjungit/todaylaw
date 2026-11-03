"""배치 완료 후 화면 캐시 무효화 호출."""

from __future__ import annotations

import httpx

from app.config import Settings
from app.notify.revalidate import trigger_revalidate


def _client(status: int, seen: list[httpx.Request]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json={})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_skipped_without_secret():
    seen: list[httpx.Request] = []
    assert await trigger_revalidate(Settings(revalidate_secret=None), _client(200, seen)) is False
    assert seen == []


async def test_posts_secret_header_to_site():
    seen: list[httpx.Request] = []
    settings = Settings(revalidate_secret="x", SITE_URL="https://todaylaw.kr/")
    assert await trigger_revalidate(settings, _client(200, seen)) is True
    assert str(seen[0].url) == "https://todaylaw.kr/api/revalidate"
    assert seen[0].headers["x-revalidate-secret"] == "x"


async def test_failure_does_not_raise():
    seen: list[httpx.Request] = []
    assert await trigger_revalidate(Settings(revalidate_secret="x"), _client(401, seen)) is False


def test_empty_env_values_mean_unset(monkeypatch):
    """`.env.example` 을 그대로 복사한 빈 값 때문에 기동이 깨지면 안 된다."""
    monkeypatch.setenv("TELEGRAM_ADMIN_CHAT_ID", "")
    monkeypatch.setenv("REVALIDATE_SECRET", "")
    settings = Settings()
    assert settings.telegram_admin_chat_id is None
    assert settings.revalidate_secret is None


async def test_warm_pages_fetches_each_path_in_order():
    from datetime import date

    from app.notify.revalidate import warm_pages, warm_paths

    seen: list[httpx.Request] = []
    settings = Settings(SITE_URL="https://todaylaw.kr/")
    today = date(2026, 11, 3)
    assert await warm_pages(settings, today, _client(200, seen)) == len(warm_paths(today))
    assert [r.url.path for r in seen][:3] == ["/", "/", "/date/2026-11-03"]
    assert all(r.method == "GET" and r.url.host == "todaylaw.kr" for r in seen)


async def test_warm_pages_counts_only_successes_and_never_raises():
    from datetime import date

    from app.notify.revalidate import warm_pages

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/calendar":
            raise httpx.ConnectError("boom")
        return httpx.Response(500 if request.url.path == "/dept" else 200)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    assert await warm_pages(Settings(), date(2026, 11, 3), client) == 4
