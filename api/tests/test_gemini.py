"""Gemini 요약기 — 실호출 없이 응답 모양과 재시도·폴백을 확인한다."""

from __future__ import annotations

import json

import httpx
import pytest

from app.ai.factory import summarizer_meta
from app.ai.gemini import GeminiSummarizer
from app.ai.summarizer import DiffPair, SummaryContext
from app.config import Settings
from app.models.enums import ItemType

GOOD = {
    "easy_name": "자동차 검사 주기 변경",
    "one_liner": "검사 주기가 바뀝니다.",
    "summary": "본문.",
}


def _ctx(**kw) -> SummaryContext:
    return SummaryContext(
        target_type=ItemType.law,
        target_id="901766",
        official_name="자동차관리법",
        diffs=[DiffPair("제43조제1항", "2년마다", "1년마다")],
        **kw,
    )


def _summarizer(handler) -> tuple[GeminiSummarizer, list[dict]]:
    seen: list[dict] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(
            {
                "url": str(request.url),
                "key": request.headers.get("x-goog-api-key"),
                "body": json.loads(request.content),
            }
        )
        return handler(len(seen))

    settings = Settings(_env_file=None, gemini_api_key="k", gemini_model="gemini-test")
    client = httpx.Client(transport=httpx.MockTransport(wrapped))
    return GeminiSummarizer(settings, client=client, wait=0), seen


def _reply(text: str) -> httpx.Response:
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def test_summarize_parses_json_and_sends_prompt():
    summarizer, seen = _summarizer(lambda n: _reply(json.dumps(GOOD, ensure_ascii=False)))
    result = summarizer.summarize(_ctx())
    assert result is not None
    assert result.easy_name == GOOD["easy_name"]
    assert result.model == "gemini-test"
    assert seen[0]["url"].endswith("/models/gemini-test:generateContent")
    assert seen[0]["key"] == "k"
    body = seen[0]["body"]
    assert "2년마다" in body["contents"][0]["parts"][0]["text"]
    assert body["generationConfig"]["responseMimeType"] == "application/json"


def test_retries_broken_json_then_gives_up():
    summarizer, seen = _summarizer(lambda n: _reply("not json"))
    assert summarizer.summarize(_ctx()) is None
    assert len(seen) == 4  # 최초 1 + 재시도 3


def test_blocked_response_then_success():
    def handler(n):
        if n == 1:
            return httpx.Response(200, json={"candidates": []})
        return _reply(json.dumps(GOOD))

    summarizer, seen = _summarizer(handler)
    assert summarizer.summarize(_ctx()) is not None
    assert len(seen) == 2


def test_transient_errors_are_retried():
    def handler(n):
        if n == 1:
            return httpx.Response(503, json={"error": {"message": "high demand"}})
        if n == 2:
            return httpx.Response(404)
        return _reply(json.dumps(GOOD))

    summarizer, seen = _summarizer(handler)
    assert summarizer.summarize(_ctx()) is not None
    assert len(seen) == 3


def test_daily_quota_stops_further_calls():
    quota = {"error": {"code": 429, "message": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}}
    summarizer, seen = _summarizer(lambda n: httpx.Response(429, json=quota))
    assert summarizer.summarize(_ctx()) is None
    assert summarizer.summarize(_ctx()) is None
    assert len(seen) == 1  # 한도 소진을 알면 재시도도, 다음 건 호출도 하지 않는다


def test_no_material_skips_call():
    summarizer, seen = _summarizer(lambda n: _reply(json.dumps(GOOD)))
    ctx = SummaryContext(target_type=ItemType.law, target_id="x", official_name="빈 법령")
    assert summarizer.summarize(ctx) is None
    assert seen == []


def test_gemini_requires_key():
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        Settings(_env_file=None, ai_provider="gemini")


def test_summarizer_meta():
    s = Settings(_env_file=None, ai_provider="gemini", gemini_api_key="k", gemini_model="g")
    assert summarizer_meta(s)[1] == "g"
    assert summarizer_meta(Settings(_env_file=None))[0] == "v0-stub"
