"""social posts

채널별(텔레그램·스레드·인스타) 게시 기록. 관리자 페이지가 채널마다 따로 올리고
상태를 보여주기 위한 테이블. 기존 텔레그램 발송(law_versions.posted_at)을 옮겨 채운다.

Revision ID: d8e4f0a2b3c6
Revises: c7d3e9f1a2b5
Create Date: 2026-11-12 22:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'd8e4f0a2b3c6'
down_revision: str | None = 'c7d3e9f1a2b5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'social_posts',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('version_id', sa.BigInteger(), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('post_id', sa.String(length=100), nullable=True),
        sa.Column(
            'posted_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(['version_id'], ['law_versions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('version_id', 'channel', name='uq_social_post'),
    )
    op.create_index(
        'idx_social_posts_posted', 'social_posts', [sa.text('posted_at DESC')], unique=False
    )
    # 이미 텔레그램에 나간 건을 옮겨 적는다 — 관리자 페이지에서 '발송됨'으로 보여야 한다
    op.execute(
        "INSERT INTO social_posts (version_id, channel, posted_at) "
        "SELECT id, 'telegram', posted_at FROM law_versions WHERE posted_at IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_index('idx_social_posts_posted', table_name='social_posts')
    op.drop_table('social_posts')
