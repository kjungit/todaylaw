"""lock supabase data api

Supabase 는 public 스키마 테이블을 Data API(공개 키 anon · 로그인 authenticated)로 열어 둔다.
이 서비스는 Data API 를 쓰지 않는다 — 서버가 테이블 주인(postgres)으로 직접 붙고, 주인은 RLS 를
거치지 않는다.
그래서 모든 테이블에 RLS 를 켜고(정책 없음 = Data API 로는 아무것도 안 보임) 두 역할의 권한을
거둔다.
앞으로 만드는 테이블에도 권한이 붙지 않게 기본 권한도 거둔다. 로컬 · 테스트 DB 처럼 역할이 없으면
RLS 만 켠다.

Revision ID: e0f1a2b3c4d5
Revises: d9e0f1a2b3c4
Create Date: 2026-11-30 15:00:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = 'e0f1a2b3c4d5'
down_revision: str | None = 'd9e0f1a2b3c4'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = ("anon", "authenticated")


def upgrade() -> None:
    op.execute(
        """
        DO $$
        DECLARE t record; r text;
        BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
          END LOOP;
          FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
              EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I', r);
              EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM %I', r);
              EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM %I', r);
              EXECUTE format(
                'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM %I', r
              );
              EXECUTE format(
                'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM %I', r
              );
              EXECUTE format(
                'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM %I', r
              );
            END IF;
          END LOOP;
        END $$;
        """
    )


def downgrade() -> None:
    # 권한은 되돌리지 않는다(다시 여는 건 사람이 판단할 일). RLS 만 끈다.
    op.execute(
        """
        DO $$
        DECLARE t record;
        BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
            EXECUTE format('ALTER TABLE public.%I DISABLE ROW LEVEL SECURITY', t.tablename);
          END LOOP;
        END $$;
        """
    )
