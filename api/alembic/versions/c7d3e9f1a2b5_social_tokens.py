"""social tokens

스레드·인스타그램 게시용 장기 토큰 저장소. 행이 있으면 그 채널에 올린다.
Meta 장기 토큰(60일)은 배치가 갱신해 다시 써야 하므로 env 가 아니라 DB 에 둔다.

Revision ID: c7d3e9f1a2b5
Revises: b4a7d2e81c55
Create Date: 2026-11-12 12:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'c7d3e9f1a2b5'
down_revision: str | None = 'b4a7d2e81c55'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'social_tokens',
        sa.Column('provider', sa.String(length=20), nullable=False),
        sa.Column('user_id', sa.String(length=50), nullable=False),
        sa.Column('access_token', sa.Text(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint('provider'),
    )


def downgrade() -> None:
    op.drop_table('social_tokens')
