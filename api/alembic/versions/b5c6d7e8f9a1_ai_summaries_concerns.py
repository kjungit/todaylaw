"""ai summaries: concerns

AI 요약(v6)에 "살펴볼 점" — 시행되면 문제가 되거나 우려될 수 있는 점 1~2문장 — 을 더한다.
이전 버전 요약과 우려할 점이 없는 형식 개정은 NULL.

Revision ID: b5c6d7e8f9a1
Revises: a4b5c6d7e8f0
Create Date: 2026-11-14 23:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'b5c6d7e8f9a1'
down_revision: str | None = 'a4b5c6d7e8f0'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('ai_summaries', sa.Column('concerns', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('ai_summaries', 'concerns')
