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
