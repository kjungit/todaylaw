"""공급자 체인 — `AI_PROVIDER=gemini,groq,openrouter`.

무료 티어는 공급자마다 하루 한도가 있다. 앞 공급자가 한도를 알리면(`exhausted`)
**같은 항목을** 다음 공급자로 다시 요약하고, 그 뒤로는 다음 공급자만 쓴다.
모두 소진되면 체인도 `exhausted` 가 되어 배치(`jobs._exhausted`)가 그 자리에서 멈춘다.

한도가 아닌 실패(JSON 이 끝내 깨짐 등)는 다음 공급자로 넘기지 않는다 — 각 요약기가 이미
재시도를 마친 결과라, 넘겨 봐야 호출만 늘고 그 항목은 다음 배치에서 다시 시도된다.
"""

from __future__ import annotations

from collections import Counter

from app.ai.summarizer import Summarizer, SummaryContext, SummaryResult


def _exhausted(summarizer: Summarizer) -> bool:
    return bool(getattr(summarizer, "exhausted", False))


class ChainSummarizer:
    def __init__(self, summarizers: list[tuple[str, Summarizer]]) -> None:
        self.summarizers = summarizers
        self.usage: Counter[str] = Counter()  # 공급자별 성공 건수 — 운영 보고에 쓴다

    @property
    def exhausted(self) -> bool:
        return all(_exhausted(s) for _, s in self.summarizers)

    def summarize(self, ctx: SummaryContext) -> SummaryResult | None:
        for name, summarizer in self.summarizers:
            if _exhausted(summarizer):
                continue
            result = summarizer.summarize(ctx)
            if result is not None:
                self.usage[name] += 1
                return result
            if not _exhausted(summarizer):
                return None  # 한도가 아닌 실패
        return None

    def usage_note(self) -> str | None:
        if not self.usage:
            return None
        return "공급자: " + " · ".join(f"{name} {n}" for name, n in self.usage.items())
