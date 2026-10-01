"""law_article_diffs and telegram curation

- law_articles 폐지: 전체 조문은 원문 아카이브에만 둔다 (docs/03 2절, docs/05).
- article_diffs → law_article_diffs: change_type / raw_clause / parse_confidence.
- law_versions: is_featured / featured_at / posted_at + 발송 대기 부분 인덱스.

비교표는 수집 시점에 다시 계산되는 파생 데이터라 이관하지 않는다.
업그레이드 후 `python -m app.ingest.run --job law_sync` 로 재생성한다.

Revision ID: 9d19ba8a1961
Revises: 0eb45c13c03f
Create Date: 2026-10-01 15:13:47.274260
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '9d19ba8a1961'
down_revision: str | None = '0eb45c13c03f'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 구 테이블을 먼저 지운다 — uq_article_diff 이름이 겹친다.
    op.drop_index('idx_diffs_version', table_name='article_diffs')
    op.drop_table('article_diffs')
    postgresql.ENUM(name='diff_parse_status').drop(op.get_bind(), checkfirst=True)
    op.drop_index('idx_articles_version', table_name='law_articles')
    op.drop_table('law_articles')

    op.create_table('law_article_diffs',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('law_version_id', sa.BigInteger(), nullable=False),
    sa.Column('article_no', sa.String(length=30), nullable=False),
    sa.Column('article_title', sa.Text(), nullable=True),
    sa.Column('before_text', sa.Text(), nullable=True),
    sa.Column('after_text', sa.Text(), nullable=True),
    sa.Column('change_type', sa.String(length=10), nullable=False),
    sa.Column('raw_clause', sa.Text(), nullable=True),
    sa.Column('parse_confidence', sa.Numeric(precision=3, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('ordering', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("change_type IN ('amend', 'insert', 'delete')", name='chk_change_type'),
    sa.CheckConstraint(
        "parse_confidence < 0.5 OR "
        "(change_type = 'amend'  AND before_text IS NOT NULL AND after_text IS NOT NULL) OR "
        "(change_type = 'insert' AND before_text IS NULL     AND after_text IS NOT NULL) OR "
        "(change_type = 'delete' AND before_text IS NOT NULL AND after_text IS NULL)",
        name='chk_diff_text',
    ),
    sa.ForeignKeyConstraint(['law_version_id'], ['law_versions.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('law_version_id', 'article_no', name='uq_article_diff')
    )
    op.create_index('idx_article_diffs_version', 'law_article_diffs', ['law_version_id', 'ordering'], unique=False)

    op.add_column('law_versions', sa.Column('is_featured', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('law_versions', sa.Column('featured_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('law_versions', sa.Column('posted_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index('idx_law_versions_pending_post', 'law_versions', ['effective_date'], unique=False, postgresql_where=sa.text('is_featured AND posted_at IS NULL'))


def downgrade() -> None:
    op.drop_index('idx_law_versions_pending_post', table_name='law_versions', postgresql_where=sa.text('is_featured AND posted_at IS NULL'))
    op.drop_column('law_versions', 'posted_at')
    op.drop_column('law_versions', 'featured_at')
    op.drop_column('law_versions', 'is_featured')

    op.drop_index('idx_article_diffs_version', table_name='law_article_diffs')
    op.drop_table('law_article_diffs')

    op.create_table('law_articles',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('law_version_id', sa.BigInteger(), nullable=False),
    sa.Column('article_no', sa.String(length=30), nullable=False),
    sa.Column('article_sub_no', sa.String(length=30), nullable=False),
    sa.Column('title', sa.Text(), nullable=True),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('ordering', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['law_version_id'], ['law_versions.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('law_version_id', 'article_no', 'article_sub_no', name='uq_article')
    )
    op.create_index('idx_articles_version', 'law_articles', ['law_version_id', 'ordering'], unique=False)
    op.create_table('article_diffs',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('law_version_id', sa.BigInteger(), nullable=False),
    sa.Column('article_no', sa.String(length=30), nullable=False),
    sa.Column('article_sub_no', sa.String(length=30), nullable=False),
    sa.Column('paragraph_no', sa.String(length=10), nullable=False),
    sa.Column('before_text', sa.Text(), nullable=True),
    sa.Column('after_text', sa.Text(), nullable=True),
    sa.Column('amendment_clause', sa.Text(), nullable=True),
    sa.Column('parse_status', sa.Enum('ok', 'partial', 'failed', name='diff_parse_status'), nullable=False),
    sa.Column('ordering', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['law_version_id'], ['law_versions.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('law_version_id', 'article_no', 'article_sub_no', 'paragraph_no', name='uq_article_diff')
    )
    op.create_index('idx_diffs_version', 'article_diffs', ['law_version_id', 'ordering'], unique=False)
