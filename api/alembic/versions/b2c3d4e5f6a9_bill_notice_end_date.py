"""bill notice end date

국회 입법예고 의견 마감일. 진행중 입법예고 목록에 있는 의안에만 채운다(ingest.jobs.notice_sync).
빈 칸 추가라 기존 행을 다시 쓰지 않는다.

Revision ID: b2c3d4e5f6a9
Revises: a1b2c3d4e5f7
Create Date: 2026-12-24 10:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'b2c3d4e5f6a9'
down_revision: str | None = 'a1b2c3d4e5f7'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("bills", sa.Column("notice_end_date", sa.Date()))
    op.create_index(
        "idx_bills_notice_end",
        "bills",
        ["notice_end_date"],
        postgresql_where=sa.text("notice_end_date IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("idx_bills_notice_end", table_name="bills")
    op.drop_column("bills", "notice_end_date")
