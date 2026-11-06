"""view counts

'지금 많이 보는 법' 을 위한 조회수 집계. KST 일 단위 버킷에 upsert 로 모아
행 경합과 쓰기 부하를 줄인다. 누가 봤는지는 저장하지 않는다(익명 집계만).

Revision ID: b4a7d2e81c55
Revises: 7c2e5a1f9b04
Create Date: 2026-11-06 12:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'b4a7d2e81c55'
down_revision: str | None = '7c2e5a1f9b04'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'view_counts',
        # enum 은 init_schema 가 이미 만들었다 — create_type=False 로 재생성을 막는다
        sa.Column(
            'target_type',
            postgresql.ENUM('bill', 'law', name='item_type', create_type=False),
            nullable=False,
        ),
        sa.Column('target_id', sa.String(length=50), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('count', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('target_type', 'target_id', 'day'),
    )
    op.create_index('idx_view_counts_day', 'view_counts', ['day'], unique=False)


def downgrade() -> None:
    op.drop_index('idx_view_counts_day', table_name='view_counts')
    op.drop_table('view_counts')
