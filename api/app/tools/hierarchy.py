"""검증 2-1 — 법령 위계 매칭 (.docs/08 3절).

    uv run python -m app.tools.hierarchy [--source live] [--ef-yd ...] [--verify-lsstmd 30]

1. 범위 안의 시행령·시행규칙 추출
2. 법령명 접두사로 모법 매칭 → 성공률 (수집과 같은 규칙: repository.parent_name_of)
3. 매칭된 쌍의 같은 날 / 다른 날 시행 비율 → 목록 '하위 법령 접기' 로직의 전제

4. (--verify-lsstmd N) 매칭된 모법 N개의 법령 체계도(lsStmd)와 대조
   · 정답: 접두사로 붙인 하위법령이 모법 체계도에 있다
   · 오답: 체계도에 없다 (이름만 비슷한 다른 법령)
   · 누락: 체계도에는 있고 범위 안에도 있는데 접두사 규칙이 못 붙였다

주의: 모법이 조회 범위 밖에서 시행되면 미매칭으로 집계된다. 범위를 넓혀 다시 재 볼 것.
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass, field

from app.ingest.client import LawClient, close_if_needed
from app.ingest.factory import make_law_client
from app.ingest.repository import parent_name_of
from app.parsers.law_structure import descendants
from app.tools._cli import base_parser, default_ef_yd, fetch_rows, pct, settings_from


@dataclass(slots=True)
class HierarchyReport:
    ef_yd: str
    subordinates: int = 0
    matched: int = 0
    same_day: int = 0
    other_day: int = 0
    unmatched: list[str] = field(default_factory=list)
    # 매칭된 쌍: 모법 law_id → 하위법령 law_id 들
    pairs: dict[str, set[str]] = field(default_factory=dict)
    subordinate_ids: dict[str, str] = field(default_factory=dict)  # 범위 안 하위법령 id → 이름


@dataclass(slots=True)
class LsStmdCheck:
    parents: int = 0
    correct: int = 0
    wrong: list[str] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)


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
        report.subordinate_ids[row.law_id] = row.name
        parents = by_name.get(found[0])
        if not parents:
            report.unmatched.append(f"{row.name} → 「{found[0]}」 없음")
            continue
        report.matched += 1
        report.pairs.setdefault(parents[0].law_id, set()).add(row.law_id)
        if any(p.effective_date == row.effective_date for p in parents):
            report.same_day += 1
        else:
            report.other_day += 1
    return report


async def verify_lsstmd(client: LawClient, report: HierarchyReport, limit: int) -> LsStmdCheck:
    """매칭된 모법 limit 개의 체계도와 대조한다. 모법 1개당 호출 1회."""
    check = LsStmdCheck()
    linked = {child for children in report.pairs.values() for child in children}
    for parent_id in sorted(report.pairs)[:limit]:
        tree = descendants(await client.structure(parent_id))
        check.parents += 1
        for child_id in sorted(report.pairs[parent_id]):
            if child_id in tree:
                check.correct += 1
            else:
                check.wrong.append(f"{parent_id} → {report.subordinate_ids[child_id]}")
        for law_id, name in tree.items():
            if law_id in report.subordinate_ids and law_id not in linked:
                check.missed.append(f"{parent_id} → {name}")
    return check


def render_check(check: LsStmdCheck) -> str:
    total = check.correct + len(check.wrong)
    lines = [
        "",
        f"## lsStmd 대조 — 모법 {check.parents}개",
        "",
        f"- 정답: {check.correct}/{total} ({pct(check.correct, total)})",
        f"- 오답(체계도에 없음): {len(check.wrong)}건",
        f"- 누락(체계도에 있으나 접두사 규칙이 못 붙임): {len(check.missed)}건",
    ]
    if check.wrong:
        lines += ["", "### 오답", *[f"- {w}" for w in check.wrong]]
    if check.missed:
        lines += ["", "### 누락", *[f"- {m}" for m in check.missed]]
    return "\n".join(lines)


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
        "- 범위 밖 모법은 미매칭으로 집계됩니다.",
    ]
    if report.unmatched:
        lines += ["", "## 미매칭", *[f"- {u}" for u in report.unmatched]]
    return "\n".join(lines)


async def main(argv: list[str] | None = None) -> int:
    parser = base_parser("검증 2-1 — 법령 위계 매칭")
    parser.add_argument(
        "--verify-lsstmd",
        type=int,
        metavar="N",
        help="매칭된 모법 N개를 법령 체계도(lsStmd)와 대조 (모법당 호출 1회)",
    )
    args = parser.parse_args(argv)
    settings = settings_from(args)
    client = make_law_client(settings)
    try:
        report = await measure(client, args.ef_yd or default_ef_yd(settings))
        print(render(report))
        if args.verify_lsstmd:
            print(render_check(await verify_lsstmd(client, report, args.verify_lsstmd)))
    finally:
        await close_if_needed(client)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
