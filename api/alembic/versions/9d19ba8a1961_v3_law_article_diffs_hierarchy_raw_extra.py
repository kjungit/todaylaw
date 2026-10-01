"""v3 law_article_diffs hierarchy raw_extra

docs v3 (신구법 API · 법령 위계 · Supabase 용량) 기준 스키마.

- law_articles 폐지: 전체 조문은 어디에도 저장하지 않는다.
- article_diffs → law_article_diffs: 출처(source)·신구법일련번호(old_and_new_seq)·개정문 원문(raw_clause).
  chk_diff_text 는 source='raw'(전/후 본문 없음) 행을 제외한다.
- law_hierarchy 신규: 모법 ↔ 하위법령.
- law_versions / bills: raw_payload(전체 응답) → raw_extra(매핑하지 않은 필드만).
  기존 raw_payload 에는 인증키가 박힌 법령상세링크가 들어 있었으므로 이관하지 않고 버린다.
- law_versions: is_featured / featured_at / posted_at + 발송 대기 부분 인덱스 (텔레그램).

비교표·raw_extra 는 수집 시 다시 채워지는 파생 데이터라 이관하지 않는다.
업그레이드 후 `python -m app.ingest.run --job law_sync` 로 재수집한다.

Revision ID: 9d19ba8a1961
Revises: 0eb45c13c03f
Create Date: 2026-10-01 16:05:53.237807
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

    op.create_table('law_hierarchy',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('parent_law_id', sa.String(length=20), nullable=False),
    sa.Column('child_law_id', sa.String(length=20), nullable=False),
    sa.Column('relation', sa.String(length=30), nullable=False),
    sa.Column('match_method', sa.String(length=20), server_default='name_prefix', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('parent_law_id <> child_law_id', name='chk_not_self'),
    sa.ForeignKeyConstraint(['child_law_id'], ['laws.law_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['parent_law_id'], ['laws.law_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('parent_law_id', 'child_law_id', name='uq_hierarchy')
    )
    op.create_index('idx_hierarchy_child', 'law_hierarchy', ['child_law_id'], unique=False)
    op.create_index('idx_hierarchy_parent', 'law_hierarchy', ['parent_law_id'], unique=False)

    op.create_table('law_article_diffs',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('law_version_id', sa.BigInteger(), nullable=False),
    sa.Column('article_no', sa.String(length=30), nullable=False),
    sa.Column('article_title', sa.Text(), nullable=True),
    sa.Column('before_text', sa.Text(), nullable=True),
    sa.Column('after_text', sa.Text(), nullable=True),
    sa.Column('change_type', sa.String(length=10), nullable=False),
    sa.Column('old_and_new_seq', sa.String(length=20), nullable=True),
    sa.Column('raw_clause', sa.Text(), nullable=True),
    sa.Column('source', sa.String(length=10), server_default='api', nullable=False),
    sa.Column('ordering', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("change_type IN ('amend', 'insert', 'delete')", name='chk_change_type'),
    sa.CheckConstraint("source IN ('api', 'parsed', 'raw')", name='chk_source'),
    sa.CheckConstraint(
        "source = 'raw' OR "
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

    op.drop_column('law_versions', 'raw_payload')
    op.add_column('law_versions', sa.Column('raw_extra', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.drop_column('bills', 'raw_payload')
    op.add_column('bills', sa.Column('raw_extra', postgresql.JSONB(astext_type=sa.Text()), nullable=True))

    op.add_column('law_versions', sa.Column('is_featured', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('law_versions', sa.Column('featured_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('law_versions', sa.Column('posted_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index('idx_law_versions_pending_post', 'law_versions', ['effective_date'], unique=False, postgresql_where=sa.text('is_featured AND posted_at IS NULL'))


def downgrade() -> None:
    op.drop_index('idx_law_versions_pending_post', table_name='law_versions', postgresql_where=sa.text('is_featured AND posted_at IS NULL'))
    op.drop_column('law_versions', 'posted_at')
    op.drop_column('law_versions', 'featured_at')
    op.drop_column('law_versions', 'is_featured')

    op.drop_column('bills', 'raw_extra')
    op.add_column('bills', sa.Column('raw_payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.drop_column('law_versions', 'raw_extra')
    op.add_column('law_versions', sa.Column('raw_payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True))

    op.drop_index('idx_article_diffs_version', table_name='law_article_diffs')
    op.drop_table('law_article_diffs')
    op.drop_index('idx_hierarchy_parent', table_name='law_hierarchy')
    op.drop_index('idx_hierarchy_child', table_name='law_hierarchy')
    op.drop_table('law_hierarchy')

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
