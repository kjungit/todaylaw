"""검증 5 원본 대조 — 비교 규칙만 (실호출 없음)."""

from __future__ import annotations

from datetime import date

from app.models.enums import RevisionType
from app.parsers.law_list import ParsedLawRow
from app.tools.source_check import compare_basic, diff_presence


def _row(effective: date, dept: str = "1613000") -> ParsedLawRow:
    return ParsedLawRow(
        law_id="010545",
        name="소방공무원 임용령",
        short_name=None,
        law_type="대통령령",
        dept_code=dept,
        dept_name=None,
        detail_url="",
        serial_no="281833",
        effective_date=effective,
        promulgation_date=date(2026, 1, 1),
        promulgation_no="35982",
        revision_type=RevisionType.일부개정,
        is_current=False,
        raw={},
    )


BASIC = {
    "법령명_한글": "소방공무원 임용령",
    "공포일자": "20260101",
    "공포번호": "35982",
    "제개정구분": "일부개정",
    "소관부처": {"content": "국토교통부", "소관부처코드": "1613000"},
    "시행일자": "20270901",
    # 실응답 그대로 — 날짜 묶음이 구분자 없이 이어진다
    "조문시행일자문자열": "20270901:제42조20280101:제36조제1항제8호,제38조",
}


def test_article_effective_dates_are_split_without_separator():
    mismatches, articles = compare_basic(_row(date(2027, 9, 1)), BASIC)
    assert mismatches == [] and articles == "제42조"
    _, later = compare_basic(_row(date(2028, 1, 1)), {**BASIC, "시행일자": "20280101"})
    assert later == "제36조제1항제8호,제38조"


def test_mismatch_is_reported_and_joint_dept_accepted():
    mismatches, _ = compare_basic(
        _row(date(2027, 9, 1), dept="1290000,1613000"), {**BASIC, "공포번호": "99999"}
    )
    assert mismatches == ["공포번호 목록=35982 본문=99999"]


def test_diff_presence_ignores_quotes_marks_and_spaces():
    body = '제6조(근로자의 의무) 근로자는 "근로감독관"이라 한다. <개정 2026.2.19>'
    found, missing = diff_presence(
        ["제6조(근로자의 의무) 근로자는 “근로감독관”이라  한다.", "없는 문장"], body
    )
    assert found == 1 and missing == ["없는 문장"]
