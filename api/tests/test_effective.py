"""조문별 시행일로 비교표 좁히기 — 표기는 2026-10-11 실응답 표본에서 그대로 가져왔다."""

from __future__ import annotations

from datetime import date

from app.models.enums import ChangeType
from app.parsers.effective import ArticleSchedule, effective_on, parse_article_dates
from app.parsers.old_and_new import OldAndNewArticle

MAIN = date(2027, 1, 1)
EARLY = date(2026, 6, 16)


def _rows(*labels: str) -> list[OldAndNewArticle]:
    return [OldAndNewArticle(label, None, "전", "후", ChangeType.amend) for label in labels]


def _labels(rows: list[OldAndNewArticle]) -> list[str]:
    return [row.label for row in rows]


def test_dates_are_split_without_separator():
    parsed = parse_article_dates("20260923:제3조20260926:제12조,제13조제1항 단서")
    assert parsed == {
        date(2026, 9, 23): ["제3조"],
        date(2026, 9, 26): ["제12조", "제13조제1항 단서"],
    }
    assert parse_article_dates(None) == {}


def test_main_date_drops_articles_that_take_effect_elsewhere():
    # 환경교육법 시행령: 본 시행일 2027-01-01, 제3조만 2026-09-26
    schedule = ArticleSchedule(MAIN, {date(2026, 9, 26): ["제3조"]})
    rows = _rows("제2조제1항", "제3조제1항", "제3조제1항제2호", "제21조제1항")
    assert _labels(effective_on(rows, MAIN, schedule)) == ["제2조제1항", "제21조제1항"]
    assert _labels(effective_on(rows, date(2026, 9, 26), schedule)) == [
        "제3조제1항",
        "제3조제1항제2호",
    ]


def test_exception_date_keeps_only_its_articles():
    # 학교폭력예방법: 본 시행일은 공포일, 제15조의2만 2027-01-01
    schedule = ArticleSchedule(date(2026, 6, 2), {MAIN: ["제15조의2"]})
    rows = _rows("제15조의2제1항", "제16조의2제2항")
    assert _labels(effective_on(rows, MAIN, schedule)) == ["제15조의2제1항"]


def test_partial_spans_stay_on_both_dates():
    # 해운법: '제15조제1항 후단' 만 먼저 — 제15조제1항 행은 두 날짜 모두에 남긴다
    schedule = ArticleSchedule(MAIN, {EARLY: ["제5조제1항", "제15조제1항 후단"]})
    rows = _rows("제5조제1항제6호", "제15조제1항", "제15조제2항", "제16조제1항제1호")
    assert _labels(effective_on(rows, MAIN, schedule)) == [
        "제15조제1항",
        "제15조제2항",
        "제16조제1항제1호",
    ]
    assert _labels(effective_on(rows, EARLY, schedule)) == ["제5조제1항제6호", "제15조제1항"]


def test_narrower_span_does_not_remove_wider_row():
    # 표기는 목 하나, 행은 항 전체 (같은 항의 여러 행은 ' (2)' 가 붙는다) — 지우지 않는다
    schedule = ArticleSchedule(MAIN, {EARLY: ["제50조제3항제3호나목", "제54조제1항제2호의2"]})
    rows = _rows("제50조제3항", "제50조제3항 (2)", "제54조제1항")
    assert effective_on(rows, MAIN, schedule) == rows


def test_branch_numbers_are_not_prefixes():
    # 제1조 가 제12조 · 제1조의2 를 덮으면 안 된다
    schedule = ArticleSchedule(MAIN, {EARLY: ["제1조"]})
    rows = _rows("제1조", "제12조", "제1조의2")
    assert _labels(effective_on(rows, MAIN, schedule)) == ["제12조", "제1조의2"]


def test_falls_back_to_all_rows_when_nothing_matches():
    rows = _rows("제2조", "제3조")
    unrelated = ArticleSchedule(date(2026, 1, 1), {MAIN: ["제99조"]})
    assert effective_on(rows, MAIN, unrelated) == rows
    unknown_day = ArticleSchedule(date(2026, 1, 1), {EARLY: ["제2조"]})
    assert effective_on(rows, MAIN, unknown_day) == rows
    assert effective_on(rows, MAIN, ArticleSchedule(MAIN)) == rows
