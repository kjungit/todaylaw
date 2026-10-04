"""하루 목록 접기 규칙 (docs/06 4절)."""

from __future__ import annotations

from datetime import date

from app.curation import split_day
from app.schemas.items import LawFact, LawItem, ParentRef

DAY = date(2026, 9, 21)


def _item(law_id: str, name: str, kind: str, parent: str | None = None) -> LawItem:
    return LawItem(
        fact=LawFact(
            law_id=law_id,
            official_name=name,
            law_type=kind,
            effective_date=DAY,
            is_current=True,
        ),
        parent=ParentRef(law_id=parent, name="모법") if parent else None,
    )


def _ids(items: list[LawItem]) -> list[str]:
    return [i.fact.law_id for i in items]


def test_same_day_subordinate_is_folded():
    main, folded = split_day(
        [_item("A", "자동차관리법", "법률"), _item("B", "자동차관리법 시행령", "대통령령", "A")]
    )
    assert (_ids(main), _ids(folded)) == (["A"], ["B"])


def test_subordinate_without_same_day_parent_stays():
    """모법이 다른 날 시행되거나 없으면 대표가 없으므로 그대로 노출한다."""
    main, folded = split_day(
        [_item("B", "자동차관리법 시행령", "대통령령", "A"), _item("C", "어떤 규칙", "부령")]
    )
    assert (_ids(main), folded) == (["B", "C"], [])


def test_org_rules_are_folded_even_without_parent():
    main, folded = split_day([_item("D", "국토교통부와 그 소속기관 직제 시행규칙", "부령")])
    assert (main, _ids(folded)) == ([], ["D"])


def test_laws_come_first_and_order_is_stable():
    main, _ = split_day(
        [
            _item("R1", "가 규칙", "부령"),
            _item("L1", "나법", "법률"),
            _item("R2", "다 규칙", "부령"),
            _item("L2", "라법", "법률"),
        ]
    )
    assert _ids(main) == ["L1", "L2", "R1", "R2"]


# --- 피드 ---------------------------------------------------------------------

from app.curation import build_feed, diff_fragment  # noqa: E402
from app.schemas.items import ChangeInfo  # noqa: E402


def _rev(item: LawItem, revision: str, changes: int = 0) -> LawItem:
    item.fact.revision_type = revision
    item.change = ChangeInfo(count=changes) if changes else None
    return item


def test_feed_threads_bundles_and_order():
    items = [
        _rev(_item("A", "검사징계법", "법률"), "일부개정", 3),
        _rev(_item("B", "검찰청법", "법률"), "타법개정"),
        _rev(_item("C", "통신비밀보호법", "법률"), "일부개정", 46),
        _rev(_item("D", "통신비밀보호법 시행령", "대통령령", "C"), "일부개정"),
        _rev(_item("E", "검찰청법 시행령", "대통령령", "B"), "타법개정"),
        _rev(_item("F", "법제처 직제", "대통령령"), "일부개정"),
        _rev(_item("G", "새 법", "법률"), "제정"),
    ]
    posts, bundles = build_feed(items)
    # 법률 → 제정 먼저 → 바뀐 곳 많은 순
    assert [p.item.fact.law_id for p in posts] == ["G", "C", "A"]
    assert [c.fact.law_id for c in posts[1].children] == ["D"]  # 하위법령은 답글
    kinds = {b.kind: _ids(b.items) for b in bundles}
    assert kinds["other_amendment"] == ["B", "E"]  # 모법이 타법개정이면 하위법령도 묶음
    assert kinds["organization"] == ["F"]


def test_diff_fragment_keeps_only_changed_span():
    head = "제18조(압수물건의 인계) ① 지방국세청장은 압수목록을 첨부하여 "
    before = head + "검사에게 인계하여야 한다."
    after = head + "사법경찰관에게 인계하여야 한다."
    b, a = diff_fragment(before, after)
    assert "검사에게" in b and "사법경찰관에게" in a
    assert b.startswith("…") and not b.startswith("…제18조")
    assert len(a) < len(after)


def test_diff_fragment_insert_and_delete():
    assert diff_fragment(None, "② 신설 조항") == (None, "② 신설 조항")
    assert diff_fragment("삭제될 조항", None) == ("삭제될 조항", None)
    long = "가" * 200
    assert diff_fragment(None, long)[1].endswith("…")


def test_diff_fragment_starts_at_word_boundary():
    head = "제3조(통신 및 대화비밀의 보호) ①누구든지 이 법과 "
    before = head + "형사소송법 또는 군사법원법의 규정에 의하지"
    after = head + "「형사소송법」, 「군사법원법」에 따르지"
    b, a = diff_fragment(before, after)
    assert b.startswith("…") and b[1] != "밀"  # '…밀의 보호)' 처럼 단어 중간에서 시작하지 않는다
    assert a.split()[0].lstrip("…") in before


# --- AI 요약 순서 -------------------------------------------------------------

from app.curation import summary_rank  # noqa: E402

TODAY = date(2026, 10, 2)


def _rank(name, kind="법률", revision="일부개정", days=0, changes=0, folded=False):
    return summary_rank(
        effective=date.fromordinal(TODAY.toordinal() + days),
        today=TODAY,
        name=name,
        law_type=kind,
        revision_type=revision,
        change_count=changes,
        folded_under_parent=folded,
    )


def test_summary_order_follows_feed():
    candidates = {
        "오늘 법률 46곳": _rank("통신비밀보호법", changes=46),
        "오늘 법률 3곳": _rank("검사징계법", changes=3),
        "오늘 제정": _rank("새 법", revision="제정"),
        "오늘 시행령": _rank("어떤 시행령", kind="대통령령", changes=50),
        "3일 후 법률": _rank("다른 법", days=3, changes=99),
        "내년 법률": _rank("먼 법", days=300, changes=99),
        "어제 법률": _rank("지난 법", days=-1, changes=99),
        "오늘 타법개정": _rank("검찰청법", revision="타법개정", changes=99),
        "오늘 직제": _rank("법제처 직제", kind="대통령령"),
        "오늘 답글 하위법령": _rank("통신비밀보호법 시행령", kind="대통령령", folded=True),
    }
    order = [k for k, _ in sorted(candidates.items(), key=lambda kv: kv[1])]
    assert order[:7] == [
        "오늘 제정",
        "오늘 법률 46곳",
        "오늘 법률 3곳",
        "오늘 시행령",
        "3일 후 법률",
        "내년 법률",
        "어제 법률",
    ]
    # 피드에서 묶음·답글로 접히는 것은 날짜와 상관없이 맨 뒤
    assert set(order[7:]) == {"오늘 타법개정", "오늘 직제", "오늘 답글 하위법령"}


def _on(law_id: str, day: date) -> LawItem:
    return LawItem(
        fact=LawFact(
            law_id=law_id, official_name=f"법령{law_id}", effective_date=day, is_current=True
        )
    )


def test_summarize_departments_counts_and_latest():
    from app.curation import summarize_departments

    today = date(2026, 10, 4)
    rows = [
        ("A", "국토교통부", _on("1", date(2026, 10, 1))),
        ("A", "국토교통부", _on("2", date(2026, 10, 4))),
        ("A", "국토교통부", _on("3", date(2026, 10, 15))),
        ("A", "국토교통부", _on("4", date(2026, 11, 1))),
        ("B", "법무부", _on("5", date(2026, 9, 30))),
        ("B", "법무부", _on("6", date(2026, 10, 20))),
    ]
    a, b = summarize_departments(rows, today)
    assert (a.dept_name, a.month_count, a.upcoming_count) == ("국토교통부", 3, 2)
    assert a.recent.law_id == "2"  # 오늘 시행분이 '최근'
    assert a.next.law_id == "3"  # 가장 가까운 예정
    assert (b.month_count, b.upcoming_count, b.recent.law_id) == (1, 1, "5")
