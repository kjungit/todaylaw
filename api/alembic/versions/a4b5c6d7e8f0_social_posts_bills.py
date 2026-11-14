"""social posts: bills

관리자 게시 관리가 발의 의안도 올릴 수 있도록 social_posts 의 대상을 법령 버전(version_id) 또는
의안(bill_id) 중 하나로 넓힌다. 기존 행은 전부 법령 버전이라 그대로 둔다.

Revision ID: a4b5c6d7e8f0
Revises: f3b4c5d6e7f9
Create Date: 2026-11-14 20:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'a4b5c6d7e8f0'
down_revision: str | None = 'f3b4c5d6e7f9'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column('social_posts', 'version_id', existing_type=sa.BigInteger(), nullable=True)
    op.add_column('social_posts', sa.Column('bill_id', sa.String(length=50), nullable=True))
    op.create_foreign_key(
        'fk_social_posts_bill', 'social_posts', 'bills', ['bill_id'], ['bill_id'], ondelete='CASCADE'
    )
    op.create_unique_constraint('uq_social_post_bill', 'social_posts', ['bill_id', 'channel'])
    op.create_check_constraint(
        'ck_social_post_target', 'social_posts', '(version_id IS NULL) <> (bill_id IS NULL)'
    )


def downgrade() -> None:
    op.execute("DELETE FROM social_posts WHERE bill_id IS NOT NULL")
    op.drop_constraint('ck_social_post_target', 'social_posts', type_='check')
    op.drop_constraint('uq_social_post_bill', 'social_posts', type_='unique')
    op.drop_constraint('fk_social_posts_bill', 'social_posts', type_='foreignkey')
    op.drop_column('social_posts', 'bill_id')
    op.alter_column('social_posts', 'version_id', existing_type=sa.BigInteger(), nullable=False)
