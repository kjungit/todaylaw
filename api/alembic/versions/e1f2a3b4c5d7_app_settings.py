"""app settings

재배포 없이 바꾸는 운영 설정(자동 게시 모드·채널·상한, 배치 보고). env 값 위에 덮어쓴다.

Revision ID: e1f2a3b4c5d7
Revises: d8e4f0a2b3c6
Create Date: 2026-11-13 10:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'e1f2a3b4c5d7'
down_revision: str | None = 'd8e4f0a2b3c6'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'app_settings',
        sa.Column('key', sa.String(length=50), nullable=False),
        sa.Column('value', sa.Text(), nullable=False),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint('key'),
    )


def downgrade() -> None:
    op.drop_table('app_settings')
