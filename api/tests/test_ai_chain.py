"""공급자 체인 — 하루 한도가 찬 공급자에서 다음 공급자로 넘어가는지."""

from __future__ import annotations

import pytest

from app.ai.chain import ChainSummarizer
from app.ai.claude import PROMPT_VERSION
from app.ai.factory import make_summarizer, provider_chain, summarizer_meta
from app.ai.summarizer import DiffPair, SummaryContext, SummaryResult
from app.config import Settings
from app.models.enums import ItemType


def _ctx(target_id: str = "901766") -> SummaryContext:
    return SummaryContext(
        target_type=ItemType.law,
        target_id=target_id,
        official_name="자동차관리법",
        diffs=[DiffPair("제43조제1항", "2년마다", "1년마다")],
    )


class Fake:
    """quota 건까지 요약하고, 그다음 호출에서 한도 소진을 알린다. broken 이면 늘 실패."""

    def __init__(self, name: str, quota: int = 99, broken: bool = False) -> None:
        self.name, self.quota, self.broken = name, quota, broken
        self.exhausted = False
        self.seen: list[str] = []

    def summarize(self, ctx: SummaryContext) -> SummaryResult | None:
        self.seen.append(ctx.target_id)
        if self.broken:
            return None
        if len(self.seen) > self.quota:
            self.exhausted = True
            return None
        return SummaryResult("쉬운 이름", "한 줄", "본문", model=self.name, prompt_version="v2")


def test_quota_moves_same_item_to_next_provider():
    first, second = Fake("gemini", quota=1), Fake("groq")
    chain = ChainSummarizer([("gemini", first), ("groq", second)])

    assert chain.summarize(_ctx("a")).model == "gemini"
    assert chain.summarize(_ctx("b")).model == "groq"  # 한도 소진 → 같은 항목을 groq 로
    assert chain.summarize(_ctx("c")).model == "groq"  # 이후엔 gemini 를 부르지 않는다
    assert first.seen == ["a", "b"]
    assert second.seen == ["b", "c"]
    assert chain.usage == {"gemini": 1, "groq": 2}
    assert chain.usage_note() == "공급자: gemini 1 · groq 2"
    assert not chain.exhausted


def test_non_quota_failure_is_not_passed_on():
    first, second = Fake("gemini", broken=True), Fake("groq")
    chain = ChainSummarizer([("gemini", first), ("groq", second)])
    assert chain.summarize(_ctx()) is None
    assert second.seen == []


def test_all_exhausted():
    chain = ChainSummarizer([("gemini", Fake("gemini", quota=0)), ("groq", Fake("groq", quota=0))])
    assert chain.summarize(_ctx()) is None
    assert chain.exhausted
    assert chain.usage_note() is None


def test_provider_chain_parsing():
    s = Settings(
        _env_file=None, ai_provider=" gemini , groq ", gemini_api_key="g", groq_api_key="q"
    )
    assert provider_chain(s) == ["gemini", "groq"]
    with pytest.raises(ValueError, match="쉼표로"):
        Settings(_env_file=None, ai_provider="gemini,nope", gemini_api_key="g")
    with pytest.raises(ValueError, match="stub"):
        Settings(_env_file=None, ai_provider="stub,gemini", gemini_api_key="g")


def test_every_provider_in_chain_needs_a_key():
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        Settings(_env_file=None, ai_provider="gemini,groq", gemini_api_key="g")


def test_factory_builds_chain_and_meta_uses_first():
    s = Settings(
        _env_file=None,
        ai_provider="groq,openrouter",
        groq_api_key="q",
        groq_model="groq-m",
        openrouter_api_key="o",
    )
    summarizer = make_summarizer(s)
    assert isinstance(summarizer, ChainSummarizer)
    assert [name for name, _ in summarizer.summarizers] == ["groq", "openrouter"]
    assert summarizer_meta(s) == (PROMPT_VERSION, "groq-m")
    # 하나면 체인으로 감싸지 않는다
    assert not isinstance(make_summarizer(Settings(_env_file=None)), ChainSummarizer)
