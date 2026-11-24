"""social posts: pending

게시 선점(발송 직전 INSERT)과 실제 게시 완료를 구분한다. 도중에 끊기면 pending 이 남아
관리자 화면이 '확인 필요' 로 보여 준다. 기존 행은 모두 완료(false).

Revision ID: d9e0f1a2b3c4
Revises: c7d8e9f0a1b2
Create Date: 2026-11-25 00:30:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'd9e0f1a2b3c4'
down_revision: str | None = 'c7d8e9f0a1b2'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'social_posts',
        sa.Column('pending', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    )


def downgrade() -> None:
    op.drop_column('social_posts', 'pending')
