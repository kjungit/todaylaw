"""검증 2 ★ — 신구법 API 커버리지 측정 (.docs/08 3절).

    uv run python -m app.tools.coverage [--source live] [--ef-yd 20261001~20270930] [--sample 30]
    uv run python -m app.tools.coverage --source live --compare-targets

1. 시행예정 법령 N건 샘플 (target=eflaw 또는 LAW_LIST_TARGET)
2. 같은 범위로 신구법 목록 조회 → (법령ID, 공포번호) 매칭률
3. 매칭된 건의 본문에서 `신구법 존재여부` 확인 → 실제 커버리지
4. 판정: 70% 이상 그대로 / 40~70% 가능한 건에만 / 40% 미만 개정문 직접 파싱 검토

신구법은 '공포 단위'라, 공포 1건이 시행일 여러 개로 쪼개지는 경우도 센다.
"""

from __future__ import annotations

import asyncio
import sys
from collections import Counter
from dataclasses import dataclass, field

from app.ingest.client import LawClient, close_if_needed
from app.ingest.factory import make_law_client
from app.ingest.jobs import JobResult, old_and_new_index
from app.parsers.old_and_new import parse_old_and_new_detail
from app.tools._cli import base_parser, default_ef_yd, fetch_rows, pct, settings_from


@dataclass(slots=True)
class CoverageReport:
    ef_yd: str
    sampled: int = 0
    matched: int = 0
    with_diff: int = 0
    unmatched: list[str] = field(default_factory=list)  # 신구법 목록에 없음
    no_data: list[str] = field(default_factory=list)  # 목록엔 있으나 존재여부 N
    split: list[str] = field(default_factory=list)  # 공포 1건 → 시행일 N건
    errors: list[str] = field(default_factory=list)

    @property
    def coverage(self) -> float:
        return self.with_diff / self.sampled if self.sampled else 0.0

    @property
    def verdict(self) -> str:
        return verdict(self.coverage)


def verdict(coverage: float) -> str:
    if coverage >= 0.7:
        return "70% 이상 → 비교표 그대로 진행"
    if coverage >= 0.4:
        return "40~70% → 가능한 건에만 노출 (폴백 전제)"
    return "40% 미만 → 개정문 직접 파싱을 2순위로 추가 검토"


async def measure(client: LawClient, ef_yd: str, sample: int = 30) -> CoverageReport:
    report = CoverageReport(ef_yd=ef_yd)
    rows = await fetch_rows(client, ef_yd, limit=sample)
    report.sampled = len(rows)

    notes = JobResult()
    index = await old_and_new_index(client, [ef_yd], 50, notes)
    report.errors.extend(notes.notes)

    promulgations = Counter((r.law_id, r.promulgation_no) for r in rows)
    report.split = [
        f"{law_id} 공포 {no} → 시행일 {count}건"
        for (law_id, no), count in promulgations.items()
        if count > 1
    ]

    for row in rows:
        label = f"{row.name} ({row.law_id}, 공포 {row.promulgation_no or '—'})"
        entry = index.get((row.law_id, row.promulgation_no or ""))
        if entry is None:
            report.unmatched.append(label)
            continue
        report.matched += 1
        try:
            detail = parse_old_and_new_detail(await client.old_and_new_detail(entry.seq))
        except Exception as exc:  # noqa: BLE001 — 측정 도구는 끝까지 센다
            report.errors.append(f"{label}: {exc}")
            continue
        if detail.exists:
            report.with_diff += 1
        else:
            report.no_data.append(label)
    return report


def render(report: CoverageReport) -> str:
    lines = [
        f"# 신구법 커버리지 — efYd={report.ef_yd}",
        "",
        f"- 샘플: {report.sampled}건",
        f"- 신구법 목록 매칭: {report.matched}건 ({pct(report.matched, report.sampled)})",
        f"- 비교표 확보(존재여부 Y): {report.with_diff}건"
        f" ({pct(report.with_diff, report.sampled)})",
        f"- **판정: {report.verdict}**",
        f"- 공포 1건 → 시행일 여러 건: {len(report.split)}건",
    ]
    for title, items in (
        ("신구법 목록에 없음", report.unmatched),
        ("존재여부 N", report.no_data),
        ("공포 분할", report.split),
        ("오류", report.errors),
    ):
        if items:
            lines += ["", f"## {title}", *[f"- {item}" for item in items]]
    return "\n".join(lines)


async def compare_targets(settings, ef_yd: str) -> str:
    """target=law vs eflaw — 같은 efYd 로 양쪽을 받아 차이를 본다 (live 전용)."""
    if settings.data_source != "live":
        return (
            "## law vs eflaw\n"
            "- fixture 모드에서는 비교할 수 없습니다. `--source live` 로 실행하세요."
        )
    found: dict[str, set[tuple[str, str]]] = {}
    for target in ("law", "eflaw"):
        client = make_law_client(settings.model_copy(update={"law_list_target": target}))
        try:
            rows = await fetch_rows(client, ef_yd)
        finally:
            await close_if_needed(client)
        found[target] = {(r.law_id, r.effective_date.isoformat()) for r in rows}
    only_law = sorted(found["law"] - found["eflaw"])
    only_eflaw = sorted(found["eflaw"] - found["law"])
    lines = [
        "## law vs eflaw",
        f"- law: {len(found['law'])}건 / eflaw: {len(found['eflaw'])}건 / 공통: "
        f"{len(found['law'] & found['eflaw'])}건",
        f"- law 에만: {len(only_law)}건 {only_law[:10]}",
        f"- eflaw 에만: {len(only_eflaw)}건 {only_eflaw[:10]}",
    ]
    return "\n".join(lines)


async def main(argv: list[str] | None = None) -> int:
    parser = base_parser("검증 2 — 신구법 API 커버리지")
    parser.add_argument("--sample", type=int, default=30)
    parser.add_argument("--compare-targets", action="store_true", help="law vs eflaw 비교 (live)")
    args = parser.parse_args(argv)
    settings = settings_from(args)
    ef_yd = args.ef_yd or default_ef_yd(settings)

    client = make_law_client(settings)
    try:
        print(render(await measure(client, ef_yd, args.sample)))
    finally:
        await close_if_needed(client)
    if args.compare_targets:
        print()
        print(await compare_targets(settings, ef_yd))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
