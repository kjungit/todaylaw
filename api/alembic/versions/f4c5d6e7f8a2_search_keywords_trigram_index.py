"""search keywords trigram index

검색이 AI 요약 키워드(`ai_summaries.keywords`)도 본다 — 이름에 그 말이 없는 법을 내용으로 찾는다.
이름 검색과 같은 방식(띄어쓰기를 지운 값에 부분 일치)이라 같은 모양의 인덱스를 건다.

Revision ID: f4c5d6e7f8a2
Revises: e0f1a2b3c4d5
Create Date: 2026-12-10 10:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = 'f4c5d6e7f8a2'
down_revision: str | None = 'e0f1a2b3c4d5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 식은 app.models.base.squash_trgm_index 와 같아야 한다.
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_summaries_keywords_trgm ON ai_summaries "
        "USING gin (replace(keywords, ' ', '') gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_summaries_keywords_trgm")
