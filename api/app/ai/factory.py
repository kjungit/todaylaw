from __future__ import annotations

from app.ai.summarizer import Summarizer
from app.config import Settings, get_settings


def make_summarizer(settings: Settings | None = None) -> Summarizer:
    settings = settings or get_settings()
    if settings.ai_provider == "claude":
        from app.ai.claude import ClaudeSummarizer

        return ClaudeSummarizer(settings)
    if settings.ai_provider == "gemini":
        from app.ai.gemini import GeminiSummarizer

        return GeminiSummarizer(settings)
    if settings.ai_provider in ("groq", "openrouter"):
        from app.ai.openai_compat import OpenAICompatSummarizer

        return OpenAICompatSummarizer(settings.ai_provider, settings)
    from app.ai.stub import StubSummarizer

    return StubSummarizer()


def summarizer_meta(settings: Settings | None = None) -> tuple[str, str]:
    """(prompt_version, model) — 이미 같은 버전 요약이 있는 대상은 배치가 건너뛴다."""
    settings = settings or get_settings()
    if settings.ai_provider == "stub":
        from app.ai.stub import MODEL, PROMPT_VERSION

        return PROMPT_VERSION, MODEL
    from app.ai.claude import PROMPT_VERSION

    if settings.ai_provider == "gemini":
        return PROMPT_VERSION, settings.gemini_model
    if settings.ai_provider in ("groq", "openrouter"):
        from app.ai.openai_compat import provider_credentials

        return PROMPT_VERSION, provider_credentials(settings, settings.ai_provider)[1]
    return PROMPT_VERSION, settings.anthropic_model
