"""함정 1: 응답이 전부 문자열. DATE 파싱이 없으면 범위 인덱스가 죽는다."""

from __future__ import annotations

from datetime import date

import pytest

from app.parsers.common import as_int, clean, parse_date, parse_date_required


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("20260115", date(2026, 1, 15)),
        (20260115, date(2026, 1, 15)),          # 문서상 int 타입
        ("2026-08-30", date(2026, 8, 30)),      # 국회 API 형식
        ("2026.8.3", date(2026, 8, 3)),
        (" 20260115 ", date(2026, 1, 15)),
        ("", None),
        ("00000000", None),                      # 0채움 = 값 없음
        ("0000-00-00", None),
        (None, None),
        ("-", None),
        ("20260230", None),                      # 존재하지 않는 날짜 → 예외 대신 None
        ("이상한값", None),
    ],
)
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_parse_date_required_raises():
    with pytest.raises(ValueError, match="시행일자"):
        parse_date_required("", "시행일자")


def test_clean_and_as_int():
    assert clean("  ") is None
    assert clean(" 국토교통부 ") == "국토교통부"
    assert as_int("1613000") == 1613000
    assert as_int("") is None
    assert as_int("abc") is None
