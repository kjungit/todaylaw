from __future__ import annotations

from datetime import datetime

from sqlalchemy import DDL, DateTime, Index, event, func, literal_column
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


# 검색용 trigram 인덱스(gin_trgm_ops)가 이 확장에 있다. 테스트의 create_all 도 먼저 만들게 한다.
event.listen(Base.metadata, "before_create", DDL("CREATE EXTENSION IF NOT EXISTS pg_trgm"))


def squash_trgm_index(name: str, column: str) -> Index:
    """띄어쓰기를 지운 값의 부분 일치(`ILIKE '%자동차%'`)용 GIN trigram 인덱스.

    식이 queries._squash 가 만드는 SQL(`replace(col, ' ', '')`)과 글자 그대로 같아야 쓰인다.
    """
    squashed = func.replace(literal_column(column), literal_column("' '"), literal_column("''"))
    expr = squashed.label(f"{column}_squashed")
    return Index(
        name,
        expr,
        postgresql_using="gin",
        postgresql_ops={f"{column}_squashed": "gin_trgm_ops"},
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
