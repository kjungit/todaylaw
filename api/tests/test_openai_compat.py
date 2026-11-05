"""OpenAI 호환 요약기(Groq · OpenRouter) — 실호출 없이 요청 모양과 재시도·한도 처리를 확인한다."""

from __future__ import annotations

import json

import httpx
import pytest

from app.ai.factory import make_summarizer, summarizer_meta
from app.ai.openai_compat import OpenAICompatSummarizer
from app.ai.summarizer import DiffPair, SummaryContext
from app.config import Settings
from app.models.enums import ItemType

GOOD = {
    "easy_name": "자동차 검사 주기 변경",
    "one_liner": "검사 주기가 바뀝니다.",
    "summary": "본문.",
}


def _ctx() -> SummaryContext:
    return SummaryContext(
        target_type=ItemType.law,
        target_id="901766",
        official_name="자동차관리법",
        diffs=[DiffPair("제43조제1항", "2년마다", "1년마다")],
    )


def _settings(**kw) -> Settings:
    return Settings(
        _env_file=None,
        openai_api_key="oa",
        openai_model="openai-test",
        groq_api_key="gk",
        groq_model="groq-test",
        openrouter_api_key="ok",
        openrouter_model="or-test:free",
        local_llm_url="http://gateway.test:8080/v1/",
        local_llm_api_key="lk",
        local_llm_model="local-test",
        **kw,
    )


def _summarizer(provider: str, handler) -> tuple[OpenAICompatSummarizer, list[dict]]:
    seen: list[dict] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(
            {
                "url": str(request.url),
                "headers": request.headers,
                "body": json.loads(request.content),
            }
        )
        return handler(len(seen))

    client = httpx.Client(transport=httpx.MockTransport(wrapped))
    return OpenAICompatSummarizer(provider, _settings(), client=client, wait=0), seen


def _reply(text: str | None) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def test_groq_request_shape():
    summarizer, seen = _summarizer("groq", lambda n: _reply(json.dumps(GOOD, ensure_ascii=False)))
    result = summarizer.summarize(_ctx())
    assert result is not None
    assert result.easy_name == GOOD["easy_name"]
    assert result.model == "groq-test"
    assert seen[0]["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert seen[0]["headers"]["authorization"] == "Bearer gk"
    body = seen[0]["body"]
    assert body["model"] == "groq-test"
    assert body["messages"][0]["role"] == "system"
    assert "2년마다" in body["messages"][1]["content"]
    assert body["response_format"] == {"type": "json_object"}


def test_openai_request_shape():
    summarizer, seen = _summarizer("openai", lambda n: _reply(json.dumps(GOOD, ensure_ascii=False)))
    result = summarizer.summarize(_ctx())
    assert result is not None
    assert result.model == "openai-test"
    assert seen[0]["url"] == "https://api.openai.com/v1/chat/completions"
    assert seen[0]["headers"]["authorization"] == "Bearer oa"
    assert seen[0]["body"]["response_format"] == {"type": "json_object"}


def test_openrouter_request_shape():
    reply = "요약입니다:\n" + json.dumps(GOOD)  # JSON 모드가 없어 앞뒤 군말이 붙어도 파싱된다
    summarizer, seen = _summarizer("openrouter", lambda n: _reply(reply))
    result = summarizer.summarize(_ctx())
    assert result is not None
    assert result.model == "or-test:free"
    assert seen[0]["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert seen[0]["headers"]["authorization"] == "Bearer ok"
    assert seen[0]["headers"]["x-title"] == "todaylaw"
    assert "response_format" not in seen[0]["body"]


def test_retries_broken_json_then_gives_up():
    summarizer, seen = _summarizer("groq", lambda n: _reply("not json"))
    assert summarizer.summarize(_ctx()) is None
    assert len(seen) == 4  # 최초 1 + 재시도 3


def test_transient_errors_are_retried():
    def handler(n):
        if n == 1:
            return httpx.Response(429, headers={"retry-after": "2"}, json={"error": "per minute"})
        if n == 2:
            return httpx.Response(503)
        if n == 3:
            return _reply(None)  # 빈 응답
        return _reply(json.dumps(GOOD))

    summarizer, seen = _summarizer("groq", handler)
    assert summarizer.summarize(_ctx()) is not None
    assert len(seen) == 4


@pytest.mark.parametrize(
    ("provider", "message"),
    [
        ("groq", "Rate limit reached for model on requests per day (RPD): Limit 1000"),
        ("openrouter", "Rate limit exceeded: free-models-per-day"),
    ],
)
def test_daily_quota_stops_further_calls(provider, message):
    quota = {"error": {"code": 429, "message": message}}
    summarizer, seen = _summarizer(provider, lambda n: httpx.Response(429, json=quota))
    assert summarizer.summarize(_ctx()) is None
    assert summarizer.summarize(_ctx()) is None
    assert summarizer.exhausted
    assert len(seen) == 1


def test_no_material_skips_call():
    summarizer, seen = _summarizer("groq", lambda n: _reply(json.dumps(GOOD)))
    ctx = SummaryContext(target_type=ItemType.law, target_id="x", official_name="빈 법령")
    assert summarizer.summarize(ctx) is None
    assert seen == []


@pytest.mark.parametrize(
    ("provider", "key"), [("openai", "OPENAI"), ("groq", "GROQ"), ("openrouter", "OPENROUTER")]
)
def test_requires_key(provider, key):
    with pytest.raises(ValueError, match=f"{key}_API_KEY"):
        Settings(_env_file=None, ai_provider=provider)


def test_factory_and_meta():
    s = _settings(ai_provider="openrouter")
    summarizer = make_summarizer(s)
    assert isinstance(summarizer, OpenAICompatSummarizer)
    assert summarizer.provider.name == "openrouter"
    assert summarizer_meta(s)[1] == "or-test:free"
    assert summarizer_meta(_settings(ai_provider="groq"))[1] == "groq-test"
    assert summarizer_meta(_settings(ai_provider="openai"))[1] == "openai-test"
    assert make_summarizer(_settings(ai_provider="openai")).provider.name == "openai"


# ── 로컬 AI 관문 서버 ────────────────────────────────────────


def test_local_request_shape():
    summarizer, seen = _summarizer("local", lambda n: _reply(json.dumps(GOOD, ensure_ascii=False)))
    result = summarizer.summarize(_ctx())
    assert result is not None
    assert result.model == "local-test"
    assert seen[0]["url"] == "http://gateway.test:8080/v1/chat/completions"
    assert seen[0]["headers"]["authorization"] == "Bearer lk"
    body = seen[0]["body"]
    assert body["response_format"] == {"type": "json_object"}
    assert body["max_tokens"] == 1024
    assert body["metadata"] == {"label": "오늘의 법 / 자동차관리법"}


def test_local_down_stops_further_calls():
    def handler(n):
        raise httpx.ConnectError("데스크탑 꺼짐")

    summarizer, seen = _summarizer("local", handler)
    assert summarizer.summarize(_ctx()) is None
    assert summarizer.summarize(_ctx()) is None
    assert summarizer.exhausted
    assert len(seen) == 1


def test_local_daily_quota():
    quota = {"error": {"message": "오늘 쓸 수 있는 토큰을 다 썼어요", "code": "rate_limit"}}
    summarizer, seen = _summarizer("local", lambda n: httpx.Response(429, json=quota))
    assert summarizer.summarize(_ctx()) is None
    assert summarizer.exhausted
    assert len(seen) == 1


def test_local_busy_is_retried():
    busy = {"error": {"message": "기다리는 요청이 너무 많아요", "code": "rate_limit_exceeded"}}

    def handler(n):
        return httpx.Response(429, json=busy) if n == 1 else _reply(json.dumps(GOOD))

    summarizer, seen = _summarizer("local", handler)
    assert summarizer.summarize(_ctx()) is not None
    assert not summarizer.exhausted
    assert len(seen) == 2


def test_remote_connection_error_is_retried():
    def handler(n):
        if n == 1:
            raise httpx.ConnectError("잠깐 끊김")
        return _reply(json.dumps(GOOD))

    summarizer, seen = _summarizer("groq", handler)
    assert summarizer.summarize(_ctx()) is not None
    assert len(seen) == 2


def test_local_requires_url_and_key():
    with pytest.raises(ValueError, match="LOCAL_LLM_URL"):
        Settings(_env_file=None, ai_provider="local", local_llm_api_key="lk")
    with pytest.raises(ValueError, match="LOCAL_LLM_URL"):
        Settings(_env_file=None, ai_provider="local", local_llm_url="http://x/v1")


def test_local_factory_and_chain_meta():
    s = _settings(ai_provider="local,groq")
    assert summarizer_meta(s)[1] == "local-test"
    assert summarizer_meta(_settings(ai_provider="local"))[1] == "local-test"
    summarizer = make_summarizer(_settings(ai_provider="local"))
    assert isinstance(summarizer, OpenAICompatSummarizer)
    assert summarizer.is_local
