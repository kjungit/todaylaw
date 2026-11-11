"""검증 4 — 백필 규모 산정 (.docs/08 3절, .docs/09 2-3-1절).

    uv run python -m app.tools.backfill [--source live] [--ef-yd ...] [--daily-limit 10000]

호출 수 = 시행일 목록 페이지 + 신구법 목록 페이지 + 신구법 본문(건당 1) + 법령 본문(건당 1).
이전 버전 본문은 조회하지 않는다(개정 전 조문은 신구법 API 가 준다).
"""

from __future__ import annotations

import asyncio
import math
import sys
from dataclasses import dataclass

from app.ingest.client import LawClient, close_if_needed
from app.ingest.factory import make_law_client
from app.parsers.law_list import total_count
from app.parsers.old_and_new import old_and_new_total
from app.tools._cli import base_parser, default_ef_yd, settings_from

PAGE = 100


@dataclass(slots=True)
class BackfillEstimate:
    ef_yd: str
    laws: int
    old_and_new: int
    daily_limit: int

    @property
    def calls(self) -> int:
        list_pages = math.ceil(self.laws / PAGE) + math.ceil(self.old_and_new / PAGE)
        return list_pages + self.old_and_new + self.laws

    @property
    def days(self) -> int:
        return max(1, math.ceil(self.calls / self.daily_limit))


async def estimate(client: LawClient, ef_yd: str, daily_limit: int = 10_000) -> BackfillEstimate:
    laws = total_count(await client.search(ef_yd, page=1))
    old_and_new = old_and_new_total(await client.old_and_new_search(ef_yd, page=1))
    return BackfillEstimate(
        ef_yd=ef_yd, laws=laws, old_and_new=old_and_new, daily_limit=daily_limit
    )


def render(est: BackfillEstimate) -> str:
    return "\n".join(
        [
            f"# 백필 규모 — efYd={est.ef_yd}",
            "",
            f"- 시행일 법령 totalCnt: {est.laws}건 → 목록 {math.ceil(est.laws / PAGE)}회"
            f" + 본문 {est.laws}회",
            f"- 신구법 totalCnt: {est.old_and_new}건 → 목록 {math.ceil(est.old_and_new / PAGE)}회"
            f" + 본문 {est.old_and_new}회",
            f"- **총 호출: {est.calls}회 / 일일 한도 {est.daily_limit:,}회 → 약 {est.days}일**",
        ]
    )


async def main(argv: list[str] | None = None) -> int:
    parser = base_parser("검증 4 — 백필 규모 산정")
    parser.add_argument("--daily-limit", type=int, default=10_000)
    args = parser.parse_args(argv)
    settings = settings_from(args)
    client = make_law_client(settings)
    try:
        ef_yd = args.ef_yd or default_ef_yd(settings)
        print(render(await estimate(client, ef_yd, args.daily_limit)))
    finally:
        await close_if_needed(client)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
