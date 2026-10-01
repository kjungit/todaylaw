"""검증 2-1 — 법령 위계 매칭 (docs/08 3절).

    uv run python -m app.tools.hierarchy [--source live] [--ef-yd ...]

1. 범위 안의 시행령·시행규칙 추출
2. 법령명 접두사로 모법 매칭 → 성공률 (수집과 같은 규칙: repository.parent_name_of)
3. 매칭된 쌍의 같은 날 / 다른 날 시행 비율 → 목록 '하위 법령 접기' 로직의 전제

주의: 모법이 조회 범위 밖에서 시행되면 미매칭으로 집계된다. 범위를 넓혀 다시 재 볼 것.
TODO(키발급): target=lsStmd(법령 체계도) 결과와 대조해 접두사 규칙의 정확도를 판단.
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass, field

from app.ingest.client import LawClient, close_if_needed
from app.ingest.factory import make_law_client
from app.ingest.repository import parent_name_of
from app.tools._cli import base_parser, default_ef_yd, fetch_rows, pct, settings_from


@dataclass(slots=True)
class HierarchyReport:
    ef_yd: str
    subordinates: int = 0
    matched: int = 0
    same_day: int = 0
    other_day: int = 0
    unmatched: list[str] = field(default_factory=list)


async def measure(client: LawClient, ef_yd: str) -> HierarchyReport:
    report = HierarchyReport(ef_yd=ef_yd)
    rows = await fetch_rows(client, ef_yd)
    by_name: dict[str, list] = {}
    for row in rows:
        by_name.setdefault(row.name, []).append(row)

    for row in rows:
        found = parent_name_of(row.name)
        if found is None:
            continue
        report.subordinates += 1
        parents = by_name.get(found[0])
        if not parents:
            report.unmatched.append(f"{row.name} → 「{found[0]}」 없음")
            continue
        report.matched += 1
        if any(p.effective_date == row.effective_date for p in parents):
            report.same_day += 1
        else:
            report.other_day += 1
    return report


def render(report: HierarchyReport) -> str:
    lines = [
        f"# 법령 위계 매칭 — efYd={report.ef_yd}",
        "",
        f"- 하위법령(시행령·시행규칙): {report.subordinates}건",
        f"- 접두사 매칭 성공: {report.matched}건 ({pct(report.matched, report.subordinates)})",
        f"- 모법과 같은 날 시행: {report.same_day}건 ({pct(report.same_day, report.matched)})"
        " → 목록에서 접힘",
        f"- 모법과 다른 날 시행: {report.other_day}건 ({pct(report.other_day, report.matched)})"
        " → 각자 날짜에 노출 + 모법 한 줄",
        "- 범위 밖 모법은 미매칭으로 집계됩니다. lsStmd 대조는 키 발급 후(TODO).",
    ]
    if report.unmatched:
        lines += ["", "## 미매칭", *[f"- {u}" for u in report.unmatched]]
    return "\n".join(lines)


async def main(argv: list[str] | None = None) -> int:
    args = base_parser("검증 2-1 — 법령 위계 매칭").parse_args(argv)
    settings = settings_from(args)
    client = make_law_client(settings)
    try:
        print(render(await measure(client, args.ef_yd or default_ef_yd(settings))))
    finally:
        await close_if_needed(client)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
