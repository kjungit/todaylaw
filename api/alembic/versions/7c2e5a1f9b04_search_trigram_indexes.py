"""search trigram indexes

검색은 띄어쓰기를 지운 이름에 부분 일치(ILIKE '%자동차%')를 건다. 인덱스가 없으면 매번
법령 · 의안 · AI 요약을 처음부터 끝까지 읽어서, 부하가 걸리면 DB 연결을 오래 붙잡는다.

Revision ID: 7c2e5a1f9b04
Revises: 3e87014458a9
Create Date: 2026-11-03 02:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = '7c2e5a1f9b04'
down_revision: str | None = '3e87014458a9'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (인덱스, 테이블, 컬럼) — 식은 app.models.base.squash_trgm_index 와 같아야 한다.
INDEXES = [
    ("idx_laws_name_trgm", "laws", "name"),
    ("idx_laws_short_name_trgm", "laws", "short_name"),
    ("idx_bills_name_trgm", "bills", "name"),
    ("idx_summaries_easy_name_trgm", "ai_summaries", "easy_name"),
]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    for name, table, column in INDEXES:
        op.execute(
            f"CREATE INDEX IF NOT EXISTS {name} ON {table} "
            f"USING gin (replace({column}, ' ', '') gin_trgm_ops)"
        )


def downgrade() -> None:
    for name, _, _ in INDEXES:
        op.execute(f"DROP INDEX IF EXISTS {name}")
