"""`expiry_date` 역채움.

문서가 세 번 "빠뜨리기 쉬움"이라고 경고한 지점이다. 백필은 시간 역순으로도,
뒤죽박죽으로도 들어오므로 **적재 순서와 무관하게** 체인이 맞아야 한다.
"""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select

from app.ingest import repository as repo
from app.models import Law, LawVersion
from app.models.enums import RevisionType
from app.parsers.law_list import ParsedLawRow


def make_row(effective: date, serial: str) -> ParsedLawRow:
    return ParsedLawRow(
        law_id="901766",
        name="자동차관리법",
        short_name=None,
        law_type="법률",
        dept_code="1613000",
        dept_name="국토교통부",
        detail_url="https://www.law.go.kr/법령/자동차관리법",
        serial_no=serial,
        effective_date=effective,
        promulgation_date=None,
        promulgation_no=None,
        revision_type=RevisionType.일부개정,
        is_current=False,
        raw={},
    )


async def _chain(session) -> list[tuple[date, date | None, bool]]:
    rows = await session.execute(
        select(LawVersion).where(LawVersion.law_id == "901766").order_by(LawVersion.effective_date)
    )
    return [(v.effective_date, v.expiry_date, v.is_current) for v in rows.scalars()]


@pytest.mark.parametrize(
    "order",
    [
        [0, 1, 2],  # 시간 순
        [2, 1, 0],  # 시간 역순 (백필)
        [1, 0, 2],  # 뒤죽박죽
    ],
)
async def test_chain_is_order_independent(session, order):
    dates = [date(2020, 1, 1), date(2023, 6, 1), date(2026, 9, 21)]
    for i in order:
        row = make_row(dates[i], serial=f"S{i}")
        await repo.upsert_law(session, row)
        await repo.upsert_law_version(session, row)
        await repo.backfill_expiry_dates(session, "901766")
    await session.commit()

    assert await _chain(session) == [
        (date(2020, 1, 1), date(2023, 5, 31), False),
        (date(2023, 6, 1), date(2026, 9, 20), False),   # 다음 시행일 - 1일
        (date(2026, 9, 21), None, True),                # 최신 버전은 무기한 + 현행
    ]


async def test_backfill_is_idempotent(session):
    row = make_row(date(2024, 3, 1), "S0")
    await repo.upsert_law(session, row)
    await repo.upsert_law_version(session, row)

    first = await repo.backfill_expiry_dates(session, "901766")
    second = await repo.backfill_expiry_dates(session, "901766")
    assert first >= 0
    assert second == 0, "두 번째 실행은 아무것도 바꾸지 않아야 한다"


async def test_versions_are_never_overwritten(session):
    """절대 규칙 1: 덮어쓰기 금지. 같은 시행일로 다시 들어와도 행이 늘지 않는다."""
    row = make_row(date(2024, 3, 1), "S0")
    await repo.upsert_law(session, row)
    await repo.upsert_law_version(session, row)
    await repo.upsert_law_version(session, row)
    await session.commit()

    rows = await session.execute(select(LawVersion).where(LawVersion.law_id == "901766"))
    assert len(list(rows.scalars())) == 1


async def test_law_master_is_updated_but_versions_append(session):
    """마스터(이름·부처)는 갱신되고, 버전은 누적된다."""
    old = make_row(date(2024, 3, 1), "S0")
    await repo.upsert_law(session, old)
    await repo.upsert_law_version(session, old)

    new = make_row(date(2026, 9, 21), "S1")
    new.dept_name = "국토교통부(개편)"
    await repo.upsert_law(session, new)
    await repo.upsert_law_version(session, new)
    await session.commit()

    law = await session.get(Law, "901766")
    assert law.dept_name == "국토교통부(개편)"
    assert len(await _chain(session)) == 2
