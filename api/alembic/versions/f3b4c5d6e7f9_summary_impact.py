"""summary impact

AI 요약에 영향도 꼬리표(life/business/public/formal). 피드 배지와 관리자 "생활 밀접만" 필터용.
이전 버전 요약은 NULL 로 둔다 — 다시 만들지 않는다.

Revision ID: f3b4c5d6e7f9
Revises: e1f2a3b4c5d7
Create Date: 2026-11-14 10:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'f3b4c5d6e7f9'
down_revision: str | None = 'e1f2a3b4c5d7'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('ai_summaries', sa.Column('impact', sa.String(length=10), nullable=True))


def downgrade() -> None:
    op.drop_column('ai_summaries', 'impact')
