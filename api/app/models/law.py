from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import DiffParseStatus, RevisionType


class Law(Base, TimestampMixin):
    """법령 마스터. 버전 무관 불변 식별자."""

    __tablename__ = "laws"

    law_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    short_name: Mapped[str | None] = mapped_column(Text)
    law_type: Mapped[str | None] = mapped_column(String(50))
    dept_code: Mapped[str | None] = mapped_column(String(20))
    dept_name: Mapped[str | None] = mapped_column(String(100))
    # 인증키(OC)를 제거하고 한글주소로 재구성한 공개용 링크만 저장한다.
    detail_url: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    versions: Mapped[list[LawVersion]] = relationship(back_populates="law")

    __table_args__ = (Index("idx_laws_dept", "dept_code"),)


class LawVersion(Base, TimestampMixin):
    """법령 버전 이력. 개정 시 새 행 추가 — 덮어쓰기 절대 금지."""

    __tablename__ = "law_versions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    law_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("laws.law_id", ondelete="CASCADE"), nullable=False
    )
    serial_no: Mapped[str | None] = mapped_column(String(20))
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    promulgation_date: Mapped[date | None] = mapped_column(Date)
    promulgation_no: Mapped[str | None] = mapped_column(String(30))
    revision_type: Mapped[RevisionType | None] = mapped_column(
        Enum(RevisionType, name="revision_type", values_callable=lambda e: [m.value for m in e])
    )
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 이 버전의 효력 종료일 = 다음 버전 시행일 - 1일. 최신 버전이면 NULL.
    expiry_date: Mapped[date | None] = mapped_column(Date)
    raw_payload: Mapped[dict | None] = mapped_column(JSONB)

    law: Mapped[Law] = relationship(back_populates="versions")
    articles: Mapped[list[LawArticle]] = relationship(back_populates="version")

    __table_args__ = (
        UniqueConstraint("law_id", "effective_date", name="uq_law_version"),
        Index("idx_law_versions_effective", text("effective_date DESC")),
        Index("idx_law_versions_law", "law_id", text("effective_date DESC")),
        Index("idx_law_versions_current", "effective_date", postgresql_where=text("is_current")),
        # 보정 ②: "이번달 시행 + 부처별" 동선이 laws JOIN 없이 1차 필터를 끝내도록 커버링 인덱스
        Index(
            "idx_law_versions_eff_covering",
            "effective_date",
            postgresql_include=["law_id", "revision_type", "is_current"],
        ),
    )


class LawArticle(Base, TimestampMixin):
    """조문. 항/호/목은 평문화해 content 한 컬럼에 병합한다."""

    __tablename__ = "law_articles"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    law_version_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("law_versions.id", ondelete="CASCADE"), nullable=False
    )
    article_no: Mapped[str] = mapped_column(String(30), nullable=False)
    # 제3조의2 의 '2'. 없으면 빈 문자열(NULL 이면 UNIQUE 가 안 먹는다).
    article_sub_no: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    title: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    ordering: Mapped[int] = mapped_column(Integer, nullable=False)

    version: Mapped[LawVersion] = relationship(back_populates="articles")

    __table_args__ = (
        UniqueConstraint("law_version_id", "article_no", "article_sub_no", name="uq_article"),
        Index("idx_articles_version", "law_version_id", "ordering"),
    )


class ArticleDiff(Base, TimestampMixin):
    """개정 전/후 비교표 — 이 서비스의 시그니처.

    AI 생성물이 아니라 **원문 발췌**이므로 ai_summaries 와 분리한다.
    매 요청마다 개정문을 재파싱하지 않기 위해 수집 시점에 1회 계산해 저장한다.
    parse_status 는 개정문 파싱 성공률 측정 지표로도 쓴다.
    """

    __tablename__ = "article_diffs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    law_version_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("law_versions.id", ondelete="CASCADE"), nullable=False
    )
    article_no: Mapped[str] = mapped_column(String(30), nullable=False)
    article_sub_no: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    # 개정문이 지목한 항 번호(예: '2'). 조 전체 개정이면 빈 문자열.
    paragraph_no: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    before_text: Mapped[str | None] = mapped_column(Text)
    after_text: Mapped[str | None] = mapped_column(Text)
    # 개정문 원문 한 줄 (사용자에게 노출하지 않고 디버깅/재처리용)
    amendment_clause: Mapped[str | None] = mapped_column(Text)
    parse_status: Mapped[DiffParseStatus] = mapped_column(
        Enum(
            DiffParseStatus,
            name="diff_parse_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=DiffParseStatus.failed,
    )
    ordering: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint(
            "law_version_id", "article_no", "article_sub_no", "paragraph_no", name="uq_article_diff"
        ),
        Index("idx_diffs_version", "law_version_id", "ordering"),
    )
