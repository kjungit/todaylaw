from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import ChangeType, RevisionType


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
    # 텔레그램 채널 큐레이션. 하루 시행 건수가 수십 건이라 관리자가 고른 것만 개별 포스팅한다.
    is_featured: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    featured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 실제 채널 발송 시각. NULL 인 건만 발송 대상 → 배치 재실행·버튼 중복 탭에도 한 번만 나간다.
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    law: Mapped[Law] = relationship(back_populates="versions")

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
        # 선별됐지만 아직 발송 안 된 건 (텔레그램 큐)
        Index(
            "idx_law_versions_pending_post",
            "effective_date",
            postgresql_where=text("is_featured AND posted_at IS NULL"),
        ),
    )


# 이 값 이상이어야 비교표로 노출한다. 미만이면 비교표를 숨기고 개정문 원문(raw_clause)을 보여준다.
DIFF_MIN_CONFIDENCE = 0.5


class ArticleDiff(Base, TimestampMixin):
    """개정 전/후 비교표 — 이 서비스의 시그니처.

    **전체 조문은 DB에 저장하지 않는다.** 원문은 아카이브(로컬/S3)에만 두고,
    여기에는 "이번 개정으로 바뀐 조문"만 남긴다. 사용처가 상세 화면 비교표 하나뿐이고
    거기 필요한 건 2~3개 조문이기 때문이다.

    AI 생성물이 아니라 **원문 발췌**이므로 ai_summaries 와 분리한다.
    파싱 실패도 버리지 않는다 — raw_clause 를 남기고 parse_confidence 를 0 으로 둔다.
    """

    __tablename__ = "law_article_diffs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    law_version_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("law_versions.id", ondelete="CASCADE"), nullable=False
    )
    # 조문 위치 라벨 (예: '제43조제2항', '제43조의2'). 위치를 못 찾으면 '개정문 3' 같은 대체 라벨.
    article_no: Mapped[str] = mapped_column(String(30), nullable=False)
    article_title: Mapped[str | None] = mapped_column(Text)
    before_text: Mapped[str | None] = mapped_column(Text)  # 신설이면 NULL
    after_text: Mapped[str | None] = mapped_column(Text)  # 삭제면 NULL
    change_type: Mapped[ChangeType] = mapped_column(
        Enum(ChangeType, native_enum=False, length=10, validate_strings=True,
             values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    # 개정문 원문 한 줄. 파싱이 실패해도 남겨 화면에 그대로 노출한다.
    raw_clause: Mapped[str | None] = mapped_column(Text)
    # 1.00 = 위치 특정 + 전/후 본문 확보, 0.30 = 위치만 특정, 0.00 = 패턴 미매칭
    parse_confidence: Mapped[float] = mapped_column(
        Numeric(3, 2, asdecimal=False), nullable=False, default=0, server_default=text("0")
    )
    ordering: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("law_version_id", "article_no", name="uq_article_diff"),
        CheckConstraint("change_type IN ('amend', 'insert', 'delete')", name="chk_change_type"),
        # 전/후 본문 정합성은 비교표로 노출되는 행(신뢰도 기준 이상)에만 강제한다.
        # 저신뢰 행은 raw_clause 만 가진 채로도 저장될 수 있어야 한다.
        CheckConstraint(
            f"parse_confidence < {DIFF_MIN_CONFIDENCE} OR "
            "(change_type = 'amend'  AND before_text IS NOT NULL AND after_text IS NOT NULL) OR "
            "(change_type = 'insert' AND before_text IS NULL     AND after_text IS NOT NULL) OR "
            "(change_type = 'delete' AND before_text IS NOT NULL AND after_text IS NULL)",
            name="chk_diff_text",
        ),
        Index("idx_article_diffs_version", "law_version_id", "ordering"),
    )
