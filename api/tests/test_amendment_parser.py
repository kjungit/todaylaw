"""개정문 파싱.

100% 자동화가 불가능한 영역이다. 중요한 건 '실패를 실패로 인지하는 것' —
미매칭 항목이 조용히 사라지면 비교표가 틀린 채로 나간다.
"""

from __future__ import annotations

import pytest

from app.parsers.amendment import AmendOp, is_preamble, parse_amendment, parse_line, success_rate


@pytest.mark.parametrize(
    ("line", "no", "sub", "para", "op", "old", "new"),
    [
        ('제43조제2항 중 "2년"을 "3년"으로 한다.', "43", "", "2",
         AmendOp.replace_phrase, "2년", "3년"),
        ('제7조제1항 중 "100분의 5"를 "100분의 3"으로 한다.', "7", "", "1",
         AmendOp.replace_phrase, "100분의 5", "100분의 3"),
        ('제4조 중 "고등학교"를 "고등학교 및 특수학교"로 한다.', "4", "", "",
         AmendOp.replace_phrase, "고등학교", "고등학교 및 특수학교"),
        ("제43조의2를 다음과 같이 신설한다.", "43", "2", "", AmendOp.insert_article, None, None),
        ("제8조를 신설한다.", "8", "", "", AmendOp.insert_article, None, None),
        ("제44조를 다음과 같이 한다.", "44", "", "", AmendOp.replace_article, None, None),
        ("제12조를 삭제한다.", "12", "", "", AmendOp.delete_article, None, None),
    ],
)
def test_supported_patterns(line, no, sub, para, op, old, new):
    target = parse_line(line)
    assert target is not None
    assert target.matched
    assert (target.article_no, target.article_sub_no, target.paragraph_no) == (no, sub, para)
    assert target.op is op
    assert target.old_phrase == old
    assert target.new_phrase == new


def test_curly_quotes_are_handled():
    target = parse_line('제5조제1항 중 “3개월”을 “6개월”로 한다.')
    assert target is not None and target.matched
    assert (target.old_phrase, target.new_phrase) == ("3개월", "6개월")


@pytest.mark.parametrize(
    "line",
    [
        "자동차관리법 일부를 다음과 같이 개정한다.",
        "개인정보 보호법 전부를 다음과 같이 개정한다.",
        "한시적 행정절차 특례에 관한 법률은 폐지한다.",
    ],
)
def test_preamble_is_not_counted_as_failure(line):
    assert is_preamble(line)
    assert parse_line(line) is None


def test_unsupported_pattern_is_isolated_not_dropped():
    """미지원 표현은 버리지 않고 matched=False 로 남긴다 → parse_status='failed' 로 격리."""
    line = "별표 2의 제3호를 삭제하고, 같은 표 제4호 및 제5호를 각각 제3호 및 제4호로 한다."
    target = parse_line(line)
    assert target is not None
    assert not target.matched
    assert target.op is AmendOp.unknown
    assert target.clause == line  # 원문은 보존된다


def test_success_rate_is_measurable():
    """실데이터로 폴백 비율을 판단하려면 성공률을 셀 수 있어야 한다."""
    targets = parse_amendment(
        [
            "자동차관리법 일부를 다음과 같이 개정한다.",
            '제43조제2항 중 "2년"을 "3년"으로 한다.',
            "제43조의2를 다음과 같이 신설한다.",
            "별표 1을 별지와 같이 한다.",
        ]
    )
    assert len(targets) == 3  # 머리말 제외
    assert success_rate(targets) == pytest.approx(2 / 3)


def test_multiple_sentences_on_one_line():
    targets = parse_amendment(
        ['제1조 중 "가"를 "나"로 한다. 제2조를 삭제한다.']
    )
    assert [t.article_no for t in targets] == ["1", "2"]


def test_nested_amendment_lines_are_flattened():
    """실응답의 개정문내용은 [["줄", "줄"]] 모양 — 리스트 표기가 본문에 새면 안 된다."""
    from app.parsers.law_article import parse_law_body

    lines = ["국회에서 의결된 테스트법을 공포한다.", '제1조 중 "갑"을 "을"로 한다.']
    basic = {"법령ID": "000001", "법령명_한글": "테스트법", "시행일자": "20261001"}
    body = parse_law_body({"법령": {"기본정보": basic, "개정문": {"개정문내용": [lines]}}})
    assert body.amendment_lines == lines


@pytest.mark.parametrize(
    "line",
    [
        "국회에서 의결된 정보통신망법 일부개정법률을 이에 공포한다",
        "국무회의의 심의를 거친 ○○법 시행령 일부개정령을 이에 공포한다",
        "대통령        이재명 (인)",
        "2026년 3월 31일",
        "국무총리        김민석",
        "국무위원 행정안전부 장관(방송미디어통신위원회 소관)        윤호중",
        "⊙법률 제21500호",
        "정보통신망 이용촉진 및 정보보호 등에 관한 법률 일부개정법률",
        "[본문과 동일하여 생략]",
        "[별표 생략]",
    ],
)
def test_promulgation_boilerplate(line):
    """공포문은 개정 내용이 아니다 — 피드 미리보기와 AI 재료에서 뺀다."""
    from app.parsers.amendment import is_boilerplate

    assert is_boilerplate(line)
    assert parse_line(line) is None


def test_real_clause_is_not_boilerplate():
    from app.parsers.amendment import is_boilerplate

    assert not is_boilerplate('제43조제2항 중 "2년"을 "3년"으로 한다.')
    assert not is_boilerplate("부칙")
