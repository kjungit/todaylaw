"""post queue

관리자가 담아 두고 한 번에 올리는 목록. 고친 본문도 함께 저장한다.

Revision ID: e5f6a7b8c9d2
Revises: d4e5f6a7b8c1
Create Date: 2027-01-02 12:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'e5f6a7b8c9d2'
down_revision: str | None = 'd4e5f6a7b8c1'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'post_queue',
        sa.Column('target', sa.String(length=60), nullable=False),
        sa.Column('caption', sa.Text(), nullable=True),
        sa.Column('channels', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('album', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint('target'),
    )
    # 다른 테이블처럼 Supabase Data API 로는 보이지 않게 (e0f1a2b3c4d5)
    op.execute('ALTER TABLE post_queue ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_table('post_queue')
