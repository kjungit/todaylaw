"""votes and petitions

본회의 표결(합계 + 의원별)과 청원. 표결은 의안당 한 줄에 의원별 배열로 담는다(models/assembly.py).
새 테이블도 Data API 로 보이지 않게 RLS 를 켠다(e0f1a2b3c4d5 와 같은 방침).

Revision ID: a1b2c3d4e5f7
Revises: f4c5d6e7f8a2
Create Date: 2026-12-14 10:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'a1b2c3d4e5f7'
down_revision: str | None = 'f4c5d6e7f8a2'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("members", "bill_votes", "petitions")


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "members",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("member_code", sa.String(20), nullable=False, unique=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("name_hanja", sa.String(50)),
        sa.Column("district", sa.String(100)),
        *_timestamps(),
    )
    op.create_table(
        "bill_votes",
        sa.Column(
            "bill_id",
            sa.String(50),
            sa.ForeignKey("bills.bill_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("vote_date", sa.Date()),
        sa.Column("member_total", sa.Integer()),
        sa.Column("vote_total", sa.Integer()),
        sa.Column("yes", sa.Integer()),
        sa.Column("no", sa.Integer()),
        sa.Column("abstain", sa.Integer()),
        sa.Column("member_ids", postgresql.ARRAY(sa.Integer())),
        sa.Column("results", postgresql.ARRAY(sa.SmallInteger())),
        sa.Column("parties", postgresql.ARRAY(sa.Text())),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        *_timestamps(),
    )
    op.create_index("idx_bill_votes_date", "bill_votes", [sa.text("vote_date DESC")])
    op.create_index(
        "idx_bill_votes_pending",
        "bill_votes",
        ["bill_id"],
        postgresql_where=sa.text("member_ids IS NULL"),
    )
    op.create_table(
        "petitions",
        sa.Column("petition_id", sa.String(50), primary_key=True),
        sa.Column("petition_no", sa.String(30)),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(20)),
        sa.Column("petitioner", sa.Text()),
        sa.Column("introducer", sa.String(100)),
        sa.Column("agree_count", sa.Integer()),
        sa.Column("received_date", sa.Date(), nullable=False),
        sa.Column("link_url", sa.Text()),
        sa.Column("pending", sa.Boolean(), nullable=False),
        sa.Column("committee", sa.String(200)),
        sa.Column("committee_date", sa.Date()),
        sa.Column("committee_result", sa.Text()),
        sa.Column("committee_result_date", sa.Date()),
        sa.Column("plenary_result", sa.Text()),
        sa.Column("plenary_date", sa.Date()),
        sa.Column("gov_transfer_date", sa.Date()),
        sa.Column("detail_loaded", sa.Boolean(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        *_timestamps(),
    )
    op.create_index("idx_petitions_received", "petitions", [sa.text("received_date DESC")])
    op.create_index("idx_petitions_pending", "petitions", ["pending"])
    for table in TABLES:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("petitions")
    op.drop_table("bill_votes")
    op.drop_table("members")
