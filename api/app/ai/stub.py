"""결정론적 스텁 요약기 — Anthropic 키 없이 파이프라인을 완성하기 위한 기본 구현.

**중요**: 여기서 나온 문장은 "AI 해설"이 아니라 자리표시자다. 그래서
`model='stub'`, `prompt_version='v0-stub'` 로 저장한다. 키를 받은 뒤
`prompt_version` 이 다른 행만 골라 재생성하면 된다(ai_summaries 의 UNIQUE 가 그 용도다).
"""

from __future__ import annotations

from app.ai.summarizer import SummaryContext, SummaryResult, fallback_easy_name

MODEL = "stub"
PROMPT_VERSION = "v0-stub"

_REVISION_HINT = {
    "제정": "새로 만들어지는 법입니다.",
    "일부개정": "일부 조문이 바뀝니다.",
    "전부개정": "법 전체가 새로 쓰였습니다.",
    "폐지": "이 법은 폐지됩니다.",
    "폐지제정": "기존 법을 없애고 새로 만듭니다.",
    "일괄개정": "여러 법이 한꺼번에 개정됩니다.",
    "일괄폐지": "여러 법이 한꺼번에 폐지됩니다.",
    "타법개정": "다른 법이 바뀌면서 함께 개정됩니다.",
    "타법폐지": "다른 법이 바뀌면서 함께 폐지됩니다.",
    "기타": "내용이 변경됩니다.",
}


class StubSummarizer:
    def summarize(self, ctx: SummaryContext) -> SummaryResult | None:
        if not ctx.has_material:
            # 재료가 없으면 생성하지 않는다 — 환각 방지.
            return None

        easy_name = fallback_easy_name(ctx)
        one_liner = self._one_liner(ctx)
        summary = self._summary(ctx)
        return SummaryResult(
            easy_name=easy_name,
            one_liner=one_liner,
            summary=summary,
            model=MODEL,
            prompt_version=PROMPT_VERSION,
        )

    @staticmethod
    def _one_liner(ctx: SummaryContext) -> str:
        if ctx.parent_law:
            return f"「{ctx.parent_law}」의 세부 규정입니다."
        if ctx.revision_type:
            hint = _REVISION_HINT.get(ctx.revision_type, "내용이 변경됩니다.")
            return f"{ctx.official_name} — {hint}"
        if ctx.committee:
            return f"{ctx.committee}에 회부된 법안입니다."
        return f"{ctx.official_name} 관련 내용입니다."

    @staticmethod
    def _summary(ctx: SummaryContext) -> str:
        parts: list[str] = []
        if ctx.source_text:
            excerpt = " ".join(ctx.source_text.split())
            parts.append(excerpt[:400] + ("…" if len(excerpt) > 400 else ""))
        for diff in ctx.diffs[:3]:
            if diff.before and diff.after:
                parts.append(
                    f"{diff.article_label}: 「{_trim(diff.before)}」 → 「{_trim(diff.after)}」"
                )
            elif diff.after:
                parts.append(f"{diff.article_label}: 신설 — {_trim(diff.after)}")
            elif diff.before:
                parts.append(f"{diff.article_label}: 삭제 — {_trim(diff.before)}")
        if not ctx.diffs:
            parts.extend(f"개정문: {_trim(clause)}" for clause in ctx.raw_clauses[:3])
        parts.append("(요약 자리표시자입니다. Anthropic API 키를 설정하면 실제 해설로 대체됩니다.)")
        return "\n".join(parts)


def _trim(text: str, limit: int = 120) -> str:
    collapsed = " ".join(text.split())
    return collapsed[:limit] + ("…" if len(collapsed) > limit else "")
