"""서비스 기준 시각 — 한국 시간(KST).

"오늘 시행"의 오늘은 한국 날짜다. Cloud Run · Vercel 은 UTC 로 돌기 때문에 `date.today()` 를 쓰면
00:00~09:00 KST 동안 어제를 오늘로 보여 준다. 날짜 판단은 전부 여기를 거친다.
"""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")


def now_kst() -> datetime:
    return datetime.now(KST)


def today_kst() -> date:
    return now_kst().date()
