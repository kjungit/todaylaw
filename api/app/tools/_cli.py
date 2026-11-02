"""검증 도구 공통 — 인자, 기본 범위, 목록 전량 조회."""

from __future__ import annotations

import argparse
from datetime import date, timedelta

from app.clock import today_kst
from app.config import Settings, get_settings
from app.ingest.client import LawClient
from app.parsers.law_list import ParsedLawRow, parse_law_search

# 픽스처는 시작 월(YYYYMM)로 파일을 고른다. 2026-09 파일에 9~10월 시행분이 들어 있다.
FIXTURE_RANGE = "20260901~20261231"


def base_parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--source", choices=["fixture", "live"], help="DATA_SOURCE 덮어쓰기")
    parser.add_argument(
        "--ef-yd",
        metavar="20261001~20270930",
        help="시행일자 범위. 생략 시 live 는 오늘~1년 후(시행예정), fixture 는 픽스처 범위.",
    )
    return parser


def settings_from(args: argparse.Namespace) -> Settings:
    settings = get_settings()
    if args.source:
        settings.data_source = args.source
    return settings


def default_ef_yd(settings: Settings, today: date | None = None) -> str:
    if settings.data_source == "fixture":
        return FIXTURE_RANGE
    today = today or today_kst()
    return f"{today:%Y%m%d}~{today + timedelta(days=365):%Y%m%d}"


async def fetch_rows(
    client: LawClient, ef_yd: str, *, limit: int | None = None, max_pages: int = 50
) -> list[ParsedLawRow]:
    """시행일 목록을 페이지 끝까지(또는 limit 건까지) 받는다."""
    rows: list[ParsedLawRow] = []
    for page in range(1, max_pages + 1):
        batch = parse_law_search(await client.search(ef_yd, page=page))
        rows.extend(batch)
        if len(batch) < 100 or (limit is not None and len(rows) >= limit):
            break
    return rows[:limit] if limit is not None else rows


def pct(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "—"
