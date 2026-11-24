"""summary keywords

AI 요약에 내용 키워드(쉼표로 이음). SNS 해시태그용.
기존 요약은 NULL 로 둔다 — 프롬프트 버전을 올리지 않으므로 다시 만들지 않는다.

Revision ID: c7d8e9f0a1b2
Revises: b5c6d7e8f9a1
Create Date: 2026-11-24 23:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = 'c7d8e9f0a1b2'
down_revision: str | None = 'b5c6d7e8f9a1'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('ai_summaries', sa.Column('keywords', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('ai_summaries', 'keywords')
