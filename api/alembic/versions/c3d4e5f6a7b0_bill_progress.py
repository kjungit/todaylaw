"""bill progress

법안 심사 경과 — 위원회 · 법사위 단계 날짜와 결과, 통과 뒤 재표결 · 정부 이송 · 공포.
앞의 것은 목록 API(ingest.jobs.bill_refresh), 뒤의 것은 의안정보 통합(passage_sync)이 채운다.
빈 칸 추가라 기존 행을 다시 쓰지 않는다.

Revision ID: c3d4e5f6a7b0
Revises: b2c3d4e5f6a9
Create Date: 2026-12-25 01:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'c3d4e5f6a7b0'
down_revision: str | None = 'b2c3d4e5f6a9'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS: tuple[tuple[str, sa.types.TypeEngine], ...] = (
    ("committee_present_date", sa.Date()),
    ("committee_proc_date", sa.Date()),
    ("committee_result", sa.String(30)),
    ("law_submit_date", sa.Date()),
    ("law_present_date", sa.Date()),
    ("law_proc_date", sa.Date()),
    ("law_result", sa.String(30)),
    ("revote_date", sa.Date()),
    ("revote_result", sa.String(30)),
    ("gov_transfer_date", sa.Date()),
    ("promulgation_date", sa.Date()),
    ("promulgation_no", sa.String(30)),
    ("promulgated_law", sa.Text()),
)


def upgrade() -> None:
    for name, kind in COLUMNS:
        op.add_column("bills", sa.Column(name, kind))


def downgrade() -> None:
    for name, _ in reversed(COLUMNS):
        op.drop_column("bills", name)
