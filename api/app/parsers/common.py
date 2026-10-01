"""공통 파싱 유틸.

함정 1 대응: 법제처 문서에는 공포일자/시행일자가 `int` 로 적혀 있지만 실제 JSON 응답은
전부 **문자열**이다. 국회 API는 또 `2026-08-30` 하이픈 형식을 쓴다(발급 후 재확인 필요).
DB에 문자열로 넣으면 범위 인덱스가 먹지 않으므로 여기서 반드시 `date` 로 변환한다.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date
from typing import Any

# 값이 없음을 뜻하는 표현들. 공공 API는 빈 문자열/0채움/공백을 섞어서 준다.
_EMPTY = {"", "0", "00000000", "0000-00-00", "-", "null", "None"}

_YMD = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_YMD_DASH = re.compile(r"^(\d{4})[-./](\d{1,2})[-./](\d{1,2})$")


def parse_date(value: object) -> date | None:
    """`"20260115"` / `"2026-01-15"` / `20260115` → `date`. 값이 없으면 None.

    형식이 아예 어긋나면 예외를 던지지 않고 None 을 돌려준다. 수집 배치가 날짜 하나 때문에
    통째로 죽는 것보다, 해당 항목만 ingest_failures 로 격리되는 편이 낫다.
    """
    if value is None:
        return None
    text = str(value).strip()
    if text in _EMPTY:
        return None

    for pattern in (_YMD, _YMD_DASH):
        m = pattern.match(text)
        if m:
            year, month, day = (int(g) for g in m.groups())
            try:
                return date(year, month, day)
            except ValueError:
                return None
    return None


def parse_date_required(value: object, field: str) -> date:
    """시행일자/발의일자처럼 없으면 행 자체가 무의미한 필드용."""
    parsed = parse_date(value)
    if parsed is None:
        raise ValueError(f"필수 날짜 필드 {field!r} 를 파싱할 수 없습니다: {value!r}")
    return parsed


def clean(value: object) -> str | None:
    """빈 문자열과 공백만 있는 값을 None 으로 정규화."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def as_int(value: object) -> int | None:
    text = clean(value)
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def as_list(value: object) -> list:
    """법제처/국회 응답은 결과가 1건이면 배열 대신 객체 하나로 내려오는 경우가 있다."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def extra_fields(
    item: dict[str, Any], used: Iterable[str], *, drop: Iterable[str] = ()
) -> dict[str, Any] | None:
    """매핑하지 않은 나머지 필드만 추린다 → `raw_extra` JSONB.

    전체 응답을 넣으면 Supabase 무료 500MB 가 빨리 찬다. 스키마 변경 추적에는
    "우리가 안 쓰는 필드"만 있으면 충분하다. 빈 값은 버린다.
    `drop` 은 보관하면 안 되는 필드(예: 인증키가 박힌 링크)다.
    """
    skip = set(used) | set(drop)
    extra = {k: v for k, v in item.items() if k not in skip and clean(v) is not None}
    return extra or None
