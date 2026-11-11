"""검증 3 — AI 요약 품질 검수표 (.docs/08 3절).

    uv run python -m app.ingest.run --job law_sync          # 먼저 데이터 적재
    uv run python -m app.tools.summary_review [--provider gemini|groq|...] [--out review.md]

비교표(신구법)가 있는 법률 5건 + 하위법령 5건을 **새로** 요약해(저장하지 않음)
사람이 판정할 markdown 표로 낸다. 합격선: 10건 중 사실 오류 0건.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.factory import make_summarizer, provider_chain
from app.ai.summarizer import Summarizer, SummaryContext
from app.config import get_settings
from app.ingest.jobs import law_contexts


def pick(contexts: list[SummaryContext], laws: int, subs: int) -> list[SummaryContext]:
    """재료가 있는 건(비교표 → 개정문 원문 순)을 우선해 법률 / 하위법령을 고른다."""
    ordered = sorted(contexts, key=lambda c: (not c.diffs, not c.raw_clauses))
    chosen = [c for c in ordered if not c.is_subordinate][:laws]
    chosen += [c for c in ordered if c.is_subordinate][:subs]
    return chosen


def render(rows: list[tuple[SummaryContext, object]]) -> str:
    lines = [
        "# AI 요약 검수표",
        "",
        "합격선: 사실 오류 0건. 하나라도 있으면 프롬프트를 고치거나 요약 범위를 좁힌다.",
        "",
        "| # | 법령 | 종류 | 재료 | 쉬운 이름 | 한 줄 설명 "
        "| 사실 오류 (O/X) | 오해 소지 | 이해도 (1~5) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    details: list[str] = []
    for i, (ctx, result) in enumerate(rows, 1):
        material = "비교표" if ctx.diffs else ("개정문 원문" if ctx.raw_clauses else "없음")
        missing = "(요약 실패 — 다시 실행)" if ctx.has_material else "(생략 — 재료 없음)"
        easy = getattr(result, "easy_name", missing)
        one = getattr(result, "one_liner", "")
        kind = ctx.law_kind or "—"
        cells = [str(i), ctx.official_name, kind, material, easy, one, "", "", ""]
        lines.append("| " + " | ".join(cells) + " |")
        details += [f"### {i}. {ctx.official_name}", ""]
        if ctx.parent_law:
            details.append(f"- 모법: {ctx.parent_law}")
        for d in ctx.diffs:
            before, after = d.before or "(신설)", d.after or "(삭제)"
            details.append(f"- {d.article_label}: 「{before}」 → 「{after}」")
        details += [f"- 개정문: {c}" for c in ctx.raw_clauses]
        details += ["", getattr(result, "summary", "(요약 없음)"), ""]
    return "\n".join([*lines, "", "## 요약 본문과 재료", "", *details])


async def build(session: AsyncSession, summarizer: Summarizer, laws: int = 5, subs: int = 5) -> str:
    contexts = pick(await law_contexts(session, limit=1000), laws, subs)
    return render([(ctx, summarizer.summarize(ctx)) for ctx in contexts])


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="검증 3 — AI 요약 검수표")
    parser.add_argument("--provider", help="AI_PROVIDER 덮어쓰기 (쉼표로 체인)")
    parser.add_argument("--laws", type=int, default=5)
    parser.add_argument("--subs", type=int, default=5)
    parser.add_argument("--out", type=Path, help="markdown 파일로 저장")
    args = parser.parse_args(argv)

    settings = get_settings()
    if args.provider:
        settings.ai_provider = args.provider
    try:
        provider_chain(settings)
    except ValueError as exc:
        parser.error(str(exc))

    from app.db import SessionLocal, engine  # noqa: PLC0415 — DB 를 쓰는 도구에서만

    try:
        async with SessionLocal() as session:
            text = await build(session, make_summarizer(settings), args.laws, args.subs)
    finally:
        await engine.dispose()
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"저장: {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
