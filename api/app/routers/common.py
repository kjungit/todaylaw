"""기간 계산 유틸 — 메인 화면의 '기간 × 유형 격자'가 쓰는 범위."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Literal

from app.clock import today_kst

Period = Literal["today", "week", "month", "next_month"]

# 목록 API 는 상한 없이 전부 돌려준다. 대신 임의 범위(from/to)는 이 길이로 막는다.
MAX_RANGE_DAYS = 92


def check_range(start: date, end: date) -> None:
    from fastapi import HTTPException

    if start > end:
        raise HTTPException(400, "from 이 to 보다 늦습니다.")
    if (end - start).days > MAX_RANGE_DAYS:
        raise HTTPException(400, f"기간은 최대 {MAX_RANGE_DAYS}일입니다.")


def resolve_period(period: Period, today: date | None = None) -> tuple[date, date]:
    today = today or today_kst()
    if period == "today":
        return today, today
    if period == "week":
        # 월요일 시작
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=6)
    if period == "month":
        return today.replace(day=1), _month_end(today.year, today.month)
    if period == "next_month":
        year, month = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        return date(year, month, 1), _month_end(year, month)
    raise ValueError(f"알 수 없는 기간: {period}")


def _month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])
