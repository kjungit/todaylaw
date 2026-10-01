"""하루 목록 큐레이션 — 법률 우선 노출, 같은 날 하위법령·직제는 접는다.

하루 시행 건수가 많아 보이는 건 법률 1건이 바뀌면 시행령·시행규칙도 함께 바뀌기 때문이다.
모두 평평하게 늘어놓으면 정작 법률이 묻힌다. 규칙(`docs/06_디자인.md` 4절):

    법률                                  → 그대로 노출
    하위법령, 모법이 **같은 날** 시행       → 접음 (모법 카드가 대표)
    하위법령, 모법 없음 / 다른 날 시행      → 그대로 노출 (대표가 될 모법이 없다)
    직제·조직 규정                         → 접음 (법령명에 "직제" 포함으로 1차 필터)

접는 건 같은 날짜 안에서만이다. 날짜가 다르면 각자 자기 날짜에 독립적으로 뜬다.
"""

from __future__ import annotations

from app.schemas.items import LawItem


def is_organization_rule(item: LawItem) -> bool:
    return "직제" in item.fact.official_name


def split_day(items: list[LawItem]) -> tuple[list[LawItem], list[LawItem]]:
    """하루치 목록 → (노출, 접힘). 입력 순서를 유지한다."""
    same_day = {item.fact.law_id for item in items}
    main: list[LawItem] = []
    folded: list[LawItem] = []
    for item in items:
        if is_organization_rule(item):
            folded.append(item)
        elif item.parent is not None and item.parent.law_id in same_day:
            folded.append(item)
        else:
            main.append(item)
    # 법률을 위로. 같은 그룹 안에서는 입력 순서를 유지한다(stable sort).
    main.sort(key=lambda item: item.fact.law_type != "법률")
    return main, folded
