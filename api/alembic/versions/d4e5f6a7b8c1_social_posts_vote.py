"""social posts: plenary vote news

같은 법안이라도 '발의' 소식과 '본회의 표결' 소식은 따로 한 번씩 올릴 수 있게 한다.
기존 의안 게시는 전부 발의 소식이다. 제약 이름은 그대로 둔다 — 배포 도중 옛 API 가
이 이름으로 ON CONFLICT 를 건다.

Revision ID: d4e5f6a7b8c1
Revises: c3d4e5f6a7b0
Create Date: 2026-12-25 05:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'd4e5f6a7b8c1'
down_revision: str | None = 'c3d4e5f6a7b0'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'social_posts',
        sa.Column('is_vote', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    )
    op.drop_constraint('uq_social_post_bill', 'social_posts', type_='unique')
    op.create_unique_constraint(
        'uq_social_post_bill', 'social_posts', ['bill_id', 'is_vote', 'channel']
    )


def downgrade() -> None:
    op.execute("DELETE FROM social_posts WHERE is_vote")
    op.drop_constraint('uq_social_post_bill', 'social_posts', type_='unique')
    op.create_unique_constraint('uq_social_post_bill', 'social_posts', ['bill_id', 'channel'])
    op.drop_column('social_posts', 'is_vote')
