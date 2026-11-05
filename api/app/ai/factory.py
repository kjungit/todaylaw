from __future__ import annotations

from app.ai.summarizer import Summarizer
from app.config import Settings, get_settings, parse_providers


def provider_chain(settings: Settings | None = None) -> list[str]:
    """`AI_PROVIDER=gemini,groq` → ["gemini", "groq"].

    CLI(`--provider`)가 생성 뒤 값을 덮어쓰면 pydantic 검증을 거치지 않으므로 쓰는 시점에 쪼갠다.
    """
    return parse_providers((settings or get_settings()).ai_provider)


def _make_one(name: str, settings: Settings) -> Summarizer:
    if name == "claude":
        from app.ai.claude import ClaudeSummarizer

        return ClaudeSummarizer(settings)
    if name == "gemini":
        from app.ai.gemini import GeminiSummarizer

        return GeminiSummarizer(settings)
    if name in ("openai", "groq", "openrouter", "local"):
        from app.ai.openai_compat import OpenAICompatSummarizer

        return OpenAICompatSummarizer(name, settings)
    from app.ai.stub import StubSummarizer

    return StubSummarizer()


def make_summarizer(settings: Settings | None = None) -> Summarizer:
    settings = settings or get_settings()
    names = provider_chain(settings)
    if len(names) == 1:
        return _make_one(names[0], settings)
    from app.ai.chain import ChainSummarizer

    return ChainSummarizer([(name, _make_one(name, settings)) for name in names])


def summarizer_meta(settings: Settings | None = None) -> tuple[str, str]:
    """(prompt_version, model) — 이미 같은 버전 요약이 있는 대상은 배치가 건너뛴다.

    체인이면 첫 공급자 기준. 저장되는 model 은 실제로 요약한 공급자의 것이다(`jobs._store`).
    """
    settings = settings or get_settings()
    first = provider_chain(settings)[0]
    if first == "stub":
        from app.ai.stub import MODEL, PROMPT_VERSION

        return PROMPT_VERSION, MODEL
    from app.ai.claude import PROMPT_VERSION

    if first == "gemini":
        return PROMPT_VERSION, settings.gemini_model
    if first in ("openai", "groq", "openrouter", "local"):
        from app.ai.openai_compat import provider_credentials

        return PROMPT_VERSION, provider_credentials(settings, first)[1]
    return PROMPT_VERSION, settings.anthropic_model
