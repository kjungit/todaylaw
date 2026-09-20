"""기간 계산 유틸 — 메인 화면의 '기간 × 유형 격자'가 쓰는 범위."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Literal

Period = Literal["today", "week", "month", "next_month"]


def resolve_period(period: Period, today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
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
