"""배치가 일시 장애에 버티는지 — 실호출 클라이언트 재시도 + 잡 하나가 죽어도 나머지 진행."""

from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.ingest import live
from app.ingest.jobs import JobResult
from app.ingest.run import JobsFailed, _attempt, _describe
from app.notify.ops import run_report


def _settings() -> Settings:
    return Settings(_env_file=None, data_source="live", law_api_oc="oc", assembly_api_key="ak")


def _client_with(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://x.test")


# 아래 autouse 픽스처가 대기를 0 으로 바꾸기 전의 실제 값
REAL_WAITS = live.RETRY_WAITS


def test_retry_window_outlasts_startup_blackout():
    # 배치가 뜬 직후 정부 API 가 최대 3분가량 안 붙었다(11-16·17·19·21).
    # 재시도 대기 합이 그보다 길어야 한다
    assert sum(REAL_WAITS) >= 240


@pytest.fixture(autouse=True)
def _no_wait(monkeypatch):
    monkeypatch.setattr(live, "RETRY_WAITS", (0.0, 0.0))


async def test_transport_error_is_retried_then_succeeds():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) < 3:
            raise httpx.ConnectTimeout("", request=request)
        return httpx.Response(200, json={"ok": True, "q": dict(request.url.params)})

    client = live.LiveLawClient(_settings())
    client._client = _client_with(handler)
    body = await client.search("20261101~20261130")
    assert body["ok"] is True and body["q"]["efYd"] == "20261101~20261130"
    assert len(calls) == 3  # 2번 실패 뒤 3번째 성공


async def test_gives_up_after_retries():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("boom", request=request)

    client = live.LiveAssemblyClient(_settings())
    client._client = _client_with(handler)
    with pytest.raises(httpx.ConnectError):
        await client.bills()
    assert calls == len(live.RETRY_WAITS) + 1


async def test_http_error_is_not_retried():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500)

    client = live.LiveLawClient(_settings())
    client._client = _client_with(handler)
    with pytest.raises(httpx.HTTPStatusError):
        await client.detail("1")
    assert calls == 1  # 서버가 응답한 오류는 재시도해도 같다


async def test_failed_job_does_not_stop_the_next_one():
    async def dies():
        raise httpx.ConnectTimeout("")

    async def works():
        return JobResult(fetched=3, upserted=3)

    reports, failures = [], []
    await _attempt("law_sync", dies(), reports, failures)
    await _attempt("bill_sync", works(), reports, failures)

    assert [job for job, _ in reports] == ["law_sync", "bill_sync"]
    assert reports[0][1].notes == ["실패: ConnectTimeout"] and reports[1][1].upserted == 3
    assert [job for job, _ in failures] == ["law_sync"]

    # 운영 보고에는 둘 다 찍히고, 머리는 실패다
    error = JobsFailed(", ".join(f"{job}: {_describe(exc)}" for job, exc in failures))
    text = run_report("all", reports, error=error)
    assert text.startswith("❌ 배치 실패") and "[bill_sync] 수집 3" in text
    assert "law_sync: ConnectTimeout" in text
