from __future__ import annotations

from app.ai.summarizer import Summarizer
from app.config import Settings, get_settings


def make_summarizer(settings: Settings | None = None) -> Summarizer:
    settings = settings or get_settings()
    if settings.ai_provider == "claude":
        from app.ai.claude import ClaudeSummarizer

        return ClaudeSummarizer(settings)
    from app.ai.stub import StubSummarizer

    return StubSummarizer()
