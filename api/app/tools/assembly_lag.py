"""국회 의안 반영 시점 관측 — 발의된 법안이 열린국회정보 API 에 언제 올라오는가.

    uv run python -m app.tools.assembly_lag              # 한 번 관측 → 로그에 한 줄 추가
    uv run python -m app.tools.assembly_lag --report     # 쌓인 로그 요약

응답에는 등록 시각이 없고 발의일(PROPOSE_DT)뿐이라, 여러 시간대에 직접 조회해 보는 수밖에 없다.
한 시간마다 돌려 두면 "그날 발의분이 처음 보인 시각"과 "건수가 다 찬 시각"을 알 수 있다.
그 결과로 bill_sync 스케줄(.docs/09)을 정한다.

로그: ~/Library/Logs/todaylaw/assembly_lag.tsv  (관측시각 \t 발의일 \t 건수, 최근 발의일 3개)
"""

from __future__ import annotations

import argparse
import asyncio
import collections
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import get_settings
from app.ingest.client import close_if_needed
from app.ingest.factory import make_assembly_client
from app.parsers.assembly import parse_bill_list

KST = ZoneInfo("Asia/Seoul")
LOG = Path.home() / "Library/Logs/todaylaw/assembly_lag.tsv"
PAGE = 300  # 하루 발의는 많아야 100건 안팎 — 최근 며칠이 충분히 들어온다


async def observe() -> list[tuple[str, str, int]]:
    settings = get_settings()
    settings.data_source = "live"
    client = make_assembly_client(settings)
    try:
        bills = parse_bill_list(await client.bills(1, PAGE))
    finally:
        await close_if_needed(client)
    counts = collections.Counter(b.propose_date.isoformat() for b in bills)
    now = datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    return [(now, day, n) for day, n in sorted(counts.items(), reverse=True)[:3]]


def report() -> None:
    """발의일마다: 처음 보인 시각 · 마지막으로 건수가 늘어난 시각 · 최종 건수."""
    if not LOG.exists():
        print("아직 관측 기록이 없습니다.")
        return
    seen: dict[str, list[tuple[str, int]]] = collections.defaultdict(list)
    for line in LOG.read_text().splitlines():
        at, day, n = line.split("\t")
        seen[day].append((at, int(n)))
    print("발의일       처음 보임          마지막 증가         최종  관측")
    for day in sorted(seen):
        rows = sorted(seen[day])
        final = rows[-1][1]
        grew = rows[0][0]
        for (_, prev), (at, n) in zip(rows, rows[1:], strict=False):
            if n > prev:
                grew = at
        print(f"{day}   {rows[0][0]}   {grew}   {final:>4}  {len(rows)}회")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", action="store_true", help="쌓인 관측 로그 요약")
    args = parser.parse_args(argv)
    if args.report:
        report()
        return 0
    rows = asyncio.run(observe())
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        for row in rows:
            f.write("\t".join(map(str, row)) + "\n")
    for row in rows:
        print(*row, sep="\t")
    return 0


if __name__ == "__main__":
    sys.exit(main())
