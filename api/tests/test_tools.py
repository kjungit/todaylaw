"""검증 도구 (.docs/08 3절). 키 발급 전에 fixture 로 판정 로직과 출력 형식을 고정해 둔다."""

from __future__ import annotations

import pytest

from app.ai.stub import StubSummarizer
from app.ingest.fixture import FixtureLawClient
from app.ingest.jobs import law_sync
from app.tools import backfill, coverage, hierarchy, summary_review
from app.tools._cli import FIXTURE_RANGE


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0.7, "70% 이상"), (0.69, "40~70%"), (0.4, "40~70%"), (0.39, "40% 미만")],
)
def test_coverage_verdict_thresholds(value, expected):
    assert coverage.verdict(value).startswith(expected)


async def test_coverage_on_fixtures(fixtures_dir):
    report = await coverage.measure(FixtureLawClient(fixtures_dir), FIXTURE_RANGE)
    assert report.sampled == 10
    assert report.matched == 3  # 자동차관리법 · 주택임대차보호법 · 자동차관리법 시행령
    assert report.with_diff == 2  # 주택임대차보호법은 존재여부 N
    assert any("주택임대차보호법" in x for x in report.no_data)
    assert report.verdict.startswith("40% 미만")
    text = coverage.render(report)
    assert "판정" in text and "신구법 목록에 없음" in text


async def test_coverage_sample_limit(fixtures_dir):
    report = await coverage.measure(FixtureLawClient(fixtures_dir), FIXTURE_RANGE, sample=4)
    assert report.sampled == 4


async def test_hierarchy_on_fixtures(fixtures_dir):
    report = await hierarchy.measure(FixtureLawClient(fixtures_dir), FIXTURE_RANGE)
    assert (report.subordinates, report.matched) == (3, 2)
    assert (report.same_day, report.other_day) == (1, 1)  # 시행규칙 9/21 · 시행령 10/15
    assert len(report.unmatched) == 1 and "직제" in report.unmatched[0]


async def test_hierarchy_verify_lsstmd(fixtures_dir):
    client = FixtureLawClient(fixtures_dir)
    report = await hierarchy.measure(client, FIXTURE_RANGE)
    check = await hierarchy.verify_lsstmd(client, report, limit=30)
    assert check.parents == 1  # 자동차관리법
    assert (check.correct, check.wrong, check.missed) == (2, [], [])
    assert "정답: 2/2" in hierarchy.render_check(check)


def test_lsstmd_live_sample(fixtures_dir):
    """실응답: 법률 → 시행령 → 시행규칙. 자치법규·행정규칙은 국가 법령 위계가 아니므로 뺀다."""
    import json

    from app.parsers.law_structure import descendants

    payload = json.loads((fixtures_dir / "lsstmd_live_sample.json").read_text(encoding="utf-8"))
    tree = descendants(payload)
    assert set(tree) == {"000850", "005397", "008606"}
    assert tree["008606"].endswith("시행규칙")


def test_lsstmd_empty_tree():
    from app.parsers.law_structure import descendants

    assert descendants({"법령체계도": {"기본정보": {}, "관련법령": "", "상하위법": ""}}) == {}


async def test_backfill_estimate_on_fixtures(fixtures_dir):
    est = await backfill.estimate(FixtureLawClient(fixtures_dir), FIXTURE_RANGE)
    assert (est.laws, est.old_and_new) == (10, 3)
    assert est.calls == 1 + 1 + 3 + 10  # 목록 2 페이지 + 신구법 본문 3 + 법령 본문 10
    assert est.days == 1


def test_backfill_days_round_up():
    est = backfill.BackfillEstimate(ef_yd="x", laws=9_000, old_and_new=2_000, daily_limit=10_000)
    assert est.calls == 90 + 20 + 2_000 + 9_000
    assert est.days == 2


async def test_summary_review_table(session, fixtures_dir):
    await law_sync(session, FixtureLawClient(fixtures_dir), ["20260901~20260930"])
    text = await summary_review.build(session, StubSummarizer(), laws=2, subs=1)
    assert "| 사실 오류 (O/X) |" in text
    rows = [line for line in text.splitlines() if line.startswith("| ") and line[2].isdigit()]
    assert len(rows) == 3
    assert "자동차관리법 | 법률 | 비교표" in rows[0], "비교표가 있는 법률이 먼저"
    assert "자동차관리법 시행령" in rows[2] and "비교표" in rows[2]
